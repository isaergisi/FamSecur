from __future__ import annotations

import argparse
import socket
import struct
import sys
from concurrent.futures import ThreadPoolExecutor

from classifier import analyze_domain
from config import get_policy
from storage import initialize, log_block, prune_events

DNS_HEADER_SIZE = 12


def parse_question(packet: bytes) -> tuple[str, int, int, int] | None:
    """DNS sorgusundaki ilk, sıkıştırılmamış soruyu çözer.

    FamSecur tek-soru DNS isteklerini işler. DNS istemcilerinin standart sorgu
    biçimi bu şekildedir; bozuk paketler güvenli biçimde upstream'e iletilir.
    """
    if len(packet) < DNS_HEADER_SIZE:
        return None
    _, _, questions, _, _, _ = struct.unpack("!HHHHHH", packet[:DNS_HEADER_SIZE])
    if questions != 1:
        return None
    pos = DNS_HEADER_SIZE
    labels: list[str] = []
    while pos < len(packet):
        length = packet[pos]
        pos += 1
        if length == 0:
            break
        if length > 63 or pos + length > len(packet):
            return None
        # DNS QNAME tel biçimi ASCII/punycode'dur. Punycode'u burada Unicode'a
        # çevirmeye gerek yok; karar motoru güvenli ASCII alan adıyla çalışır.
        labels.append(packet[pos : pos + length].decode("ascii", errors="ignore"))
        pos += length
    if pos + 4 > len(packet):
        return None
    query_type, query_class = struct.unpack("!HH", packet[pos : pos + 4])
    return ".".join(labels).lower(), query_type, query_class, pos + 4


def nxdomain_response(query: bytes, question_end: int) -> bytes:
    transaction_id = query[:2]
    # QR=1, RD aynalanır, RA=1, RCODE=NXDOMAIN
    request_flags = struct.unpack("!H", query[2:4])[0]
    flags = 0x8000 | (request_flags & 0x0100) | 0x0080 | 0x0003
    return transaction_id + struct.pack("!HHHHH", flags, 1, 0, 0, 0) + query[DNS_HEADER_SIZE:question_end]


def portal_response(query: bytes, question: tuple[str, int, int, int], portal_ip: str) -> bytes:
    """A kaydı istenince yerel uyarı sunucusuna döner; diğer tiplerde NXDOMAIN.

    HTTPS'de sertifika doğrulaması nedeniyle DNS tek başına temiz bir uyarı
    sayfası gösteremez. Bu yanıt, router'da HTTP yönlendirmesi olan kurulumlar
    için isteğe bağlıdır.
    """
    _, query_type, query_class, question_end = question
    if query_type != 1 or query_class != 1 or portal_ip == "0.0.0.0":
        return nxdomain_response(query, question_end)
    request_flags = struct.unpack("!H", query[2:4])[0]
    flags = 0x8000 | (request_flags & 0x0100) | 0x0080
    header = query[:2] + struct.pack("!HHHHH", flags, 1, 1, 0, 0)
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + socket.inet_aton(portal_ip)
    return header + query[DNS_HEADER_SIZE:question_end] + answer


def relay_to_upstream(packet: bytes, upstream: str) -> bytes | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as upstream_socket:
            upstream_socket.settimeout(2.0)
            upstream_socket.sendto(packet, (upstream, 53))
            response, _ = upstream_socket.recvfrom(4096)
            return response
    except OSError as error:
        print(f"[DNS] Upstream erişilemedi: {error}", file=sys.stderr)
        return None


class DnsFilter:
    def handle(self, packet: bytes, client: tuple[str, int]) -> bytes | None:
        policy = get_policy()
        question = parse_question(packet)
        if question:
            domain, _, _, _ = question
            decision = analyze_domain(
                domain,
                policy["enabled_categories"],
                int(policy["risk_threshold"]),
            )
            if decision.action == "block":
                log_block(
                    domain,
                    decision.category or "unknown",
                    decision.score,
                    ", ".join(decision.reasons),
                )
                print(f"[ENGEL] {domain} | {decision.category} | {decision.score}/100")
                if policy["enforcement_mode"] == "notice":
                    return portal_response(packet, question, policy["portal_ip"])
                return nxdomain_response(packet, question[3])
        return relay_to_upstream(packet, policy["upstream_dns"])


def serve(listen: str, port: int) -> None:
    initialize()
    prune_events()
    filter_engine = DnsFilter()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, ThreadPoolExecutor(max_workers=64) as pool:
        sock.bind((listen, port))
        print(f"FamSecur DNS filtresi udp://{listen}:{port} üzerinde çalışıyor")
        while True:
            packet, client = sock.recvfrom(4096)
            future = pool.submit(filter_engine.handle, packet, client)

            def send_response(done, target=client):
                try:
                    response = done.result()
                    if response:
                        sock.sendto(response, target)
                except OSError as error:
                    print(f"[DNS] İstemciye yanıt gönderilemedi: {error}", file=sys.stderr)

            future.add_done_callback(send_response)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FamSecur DNS filtre proxy'si")
    parser.add_argument("--listen", default="127.0.0.1", help="Dinlenecek IPv4 adresi")
    parser.add_argument("--port", type=int, default=5353, help="UDP portu (üretimde 53)")
    args = parser.parse_args()
    serve(args.listen, args.port)
