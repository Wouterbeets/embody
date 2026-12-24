#!/usr/bin/env python3
"""A mind that hands its wake to someone else: sends the prompt to a local port and waits for the answer."""
import socket
import sys

with socket.create_connection(("127.0.0.1", int(sys.argv[1]))) as conn:
    conn.sendall(sys.stdin.buffer.read())
    conn.shutdown(socket.SHUT_WR)
    conn.recv(1)
