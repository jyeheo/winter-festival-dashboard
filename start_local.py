"""Start Dash and open the local URL after it responds. Stop with Ctrl+C.

If the port is already in use, the next free port is used instead.
"""
import argparse
import socket
import threading
import time
import urllib.request
import webbrowser

from app import app

HOST = "127.0.0.1"


def port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, port))
        except OSError:
            return False
    return True


def find_free_port(start, tries=20):
    for port in range(start, start + tries):
        if port_is_free(port):
            return port
    raise SystemExit(f"Ports {start}-{start + tries - 1} are all in use. Run with --port <number>.")


def open_when_ready(url):
    for _ in range(80):
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except (OSError, TimeoutError):
            time.sleep(.25)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8053)
    args = parser.parse_args()
    port = find_free_port(args.port)
    if port != args.port:
        print(f"Port {args.port} is in use, so using {port} instead.")
    url = f"http://{HOST}:{port}/"
    print(f"Open {url} (stop with Ctrl+C)")
    threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    app.run(host=HOST, port=port, debug=False)
