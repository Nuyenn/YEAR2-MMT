import sys, socket

from ServerWorker import ServerWorker


class Server:

    def main(self):
        # 1. Validation: Kiểm tra các tham số đầu vào có hợp lệ
        if len(sys.argv) != 2:
            print("Error: Invalid number of arguments.")
            print("[Usage: Server.py Server_port]")
            return  # Stop the program immediately

        # 2. Validation: Check if Port is an integer
        try:
            SERVER_PORT = int(sys.argv[1])
        except ValueError:
            print("Error: Server_port must be an integer.")
            print("[Usage: Server.py Server_port]")
            return  # Stop the program immediately

        # 3. Socket Initialization
        rtspSocket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        rtspSocket.bind(('', SERVER_PORT))
        rtspSocket.listen(5)

        # 4. Success Message
        print("--------------------------------------------------")
        print(f"[*] RTSP Server is starting...")
        print(f"[*] Listening on port: {SERVER_PORT}")
        print(f"[*] Waiting for Client connection...")
        print("--------------------------------------------------")

        # 5. Connection Loop
        while True:
            clientInfo = {}
            clientInfo['rtspSocket'] = rtspSocket.accept()

            # Log new connection
            clientAddr = clientInfo['rtspSocket'][1]
            print(f"[*] Accepted connection from: {clientAddr[0]}:{clientAddr[1]}")

            ServerWorker(clientInfo).run()


if __name__ == "__main__":
    (Server()).main()
