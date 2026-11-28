import socket
try:
    socket.create_connection(('api.tavily.com', 443))
except RuntimeError as error:
    print(error)
