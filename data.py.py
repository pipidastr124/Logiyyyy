# data.py  —  LogiTalk server
import socket
import threading

HOST = "127.0.0.1"
PORT = 8080

clients = []
clients_lock = threading.Lock()


def broadcast(data: bytes, exclude_socket=None):
    with clients_lock:
        targets = [c for c in clients if c != exclude_socket]
    for client in targets:
        try:
            client.sendall(data)
        except Exception:
            pass


def handle_client(client_socket: socket.socket):
    """
    Messages are newline-delimited.
    Two types:
      TEXT@username@message text
      IMG@username@<base64 data>
    """
    buf = b""
    while True:
        try:
            chunk = client_socket.recv(65536)
            if not chunk:
                break
            buf += chunk
            # Flush complete lines
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                broadcast(line + b"\n", exclude_socket=client_socket)
        except Exception:
            break

    with clients_lock:
        if client_socket in clients:
            clients.remove(client_socket)
    client_socket.close()


def main():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen(10)
    print(f"Сервер запущено на {HOST}:{PORT}")

    while True:
        client_socket, addr = server_socket.accept()
        print(f"Підключився клієнт: {addr}")
        with clients_lock:
            clients.append(client_socket)
        threading.Thread(target=handle_client, args=(client_socket,), daemon=True).start()


if __name__ == "__main__":
    main()