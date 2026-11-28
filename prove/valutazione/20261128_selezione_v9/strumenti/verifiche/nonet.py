import socket
def _blocked(*a, **k): raise RuntimeError('RETE BLOCCATA')
socket.socket.connect = _blocked; socket.create_connection = _blocked; socket.getaddrinfo = _blocked
