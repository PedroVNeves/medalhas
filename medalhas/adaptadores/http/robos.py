"""Reconhece robôs pelo User-Agent e confirma os buscadores pelo DNS.

O User-Agent é só o que o cliente diz ser: qualquer um pode escrever "Googlebot". Google e Bing documentam a mesma
conferência: o nome reverso do IP fica num domínio deles, e esse nome aponta de volta para o mesmo IP.
"""
import ipaddress
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TempoEsgotado  # no Python 3.10 não é o TimeoutError embutido

# trecho do User-Agent -> finais aceitos do nome reverso. googleusercontent.com fica fora: é também de clientes
# do Google Cloud
BUSCADORES = {
    "googlebot": (".googlebot.com", ".google.com"),
    "google-inspectiontool": (".googlebot.com", ".google.com"),
    "bingbot": (".search.msn.com",),
}
ESPERA_DNS = 2                 # segundos; sem resposta, vale como não confirmado
VALIDADE = 24 * 3600           # quanto tempo a conferência vale
VALIDADE_FALHA = 10 * 60       # o DNS falhou ou demorou: tenta de novo antes
MAX_GUARDADOS = 5000

# Identificação usada por um robô que varreu os perfis em dezembro de 2026 (de 72% a 85% dos acessos). É só uma
# versão velha de navegador, então pode ser uma pessoa: esses acessos dividem uma cota em vez de serem bloqueados.
# Edge e Opera também trazem "Chrome/145." e ficam fora.
SUSPEITO = ("windows nt", "chrome/145.")
OUTROS_NAVEGADORES = ("edg/", "opr/")

_dns = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dns")
_lock = threading.Lock()
_conferidos: dict = {}         # (ip, finais) -> (confirmado, instante em que deixa de valer)


def _confere_no_dns(ip: str, finais: tuple[str, ...]) -> bool:
    """O nome reverso do IP termina num dos `finais` e aponta de volta para o IP. OSError se o DNS falhar."""
    nome = socket.gethostbyaddr(ip)[0].rstrip(".").lower()
    if not nome.endswith(finais):
        return False
    volta = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(nome, None)}
    return ipaddress.ip_address(ip) in volta


def suspeito(agente: str) -> bool:
    """O User-Agent é o do robô de coleta: Chrome 145 no Windows."""
    agente = agente.lower()
    return all(t in agente for t in SUSPEITO) and not any(t in agente for t in OUTROS_NAVEGADORES)


def buscador_confirmado(ip: str, agente: str) -> bool:
    """O cliente se diz Google ou Bing e o DNS confirma. Na dúvida (DNS fora do ar, IP inválido), False."""
    agente = agente.lower()
    finais = next((f for trecho, f in BUSCADORES.items() if trecho in agente), None)
    if not finais:
        return False
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return False
    chave, agora = (ip, finais), time.monotonic()
    with _lock:
        guardado = _conferidos.get(chave)
    if guardado and guardado[1] > agora:
        return guardado[0]
    try:
        confirmado, validade = _dns.submit(_confere_no_dns, ip, finais).result(timeout=ESPERA_DNS), VALIDADE
    except (OSError, ValueError, TempoEsgotado):
        confirmado, validade = False, VALIDADE_FALHA
    with _lock:
        if len(_conferidos) >= MAX_GUARDADOS:
            _conferidos.clear()
        _conferidos[chave] = (confirmado, agora + validade)
    return confirmado
