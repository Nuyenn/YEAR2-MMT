from random import randint
import sys, traceback, threading, socket

from VideoStream import VideoStream
from RtpPacket import RtpPacket


class ServerWorker:
    SETUP = 'SETUP'
    SETUP_HD = 'SETUP_HD'  # [MỚI] Thêm hằng số SETUP_HD
    PLAY = 'PLAY'
    PAUSE = 'PAUSE'
    TEARDOWN = 'TEARDOWN'

    INIT = 0
    READY = 1
    PLAYING = 2
    state = INIT

    OK_200 = 0
    FILE_NOT_FOUND_404 = 1
    CON_ERR_500 = 2

    clientInfo = {}

    def __init__(self, clientInfo):
        self.clientInfo = clientInfo

    def run(self):
        threading.Thread(target=self.recvRtspRequest).start()

    def recvRtspRequest(self):
        """Nhận request từ Client với xử lý lỗi ngắt kết nối."""
        connSocket = self.clientInfo['rtspSocket'][0]
        while True:
            try:
                data = connSocket.recv(256)
                if data:
                    print("Data received:\n" + data.decode("utf-8"))
                    self.processRtspRequest(data.decode("utf-8"))
                else:
                    # Client ngắt kết nối nhẹ nhàng
                    break
            except ConnectionResetError:
                # [FIX LỖI 10054] Client ngắt kết nối đột ngột
                print("Client disconnected forcefully.")
                break
            except Exception as e:
                print(f"Connection Error: {e}")
                break

    """----------------Thay đổi hàm này để Xử lí SD và HD----------------------"""

    def processRtspRequest(self, data):
        request = data.split('\n')
        line1 = request[0].split(' ')
        requestType = line1[0]
        filename = line1[1]
        seq = request[1].split(' ')

        if requestType == self.SETUP or requestType == self.SETUP_HD:
            if self.state == self.INIT:
                print("processing SETUP\n")
                try:
                    # [SỬA QUAN TRỌNG] Xác định Header Size
                    current_header_size = 5  # Mặc định là SD (file gốc)

                    if requestType == self.SETUP_HD:
                        print("Switching to HD mode")
                        current_header_size = 10  # Nếu là HD thì dùng 10
                        if "HD" not in filename:
                            filename = filename.replace(".", "HD.")

                    # Truyền header_size vào VideoStream
                    self.clientInfo['videoStream'] = VideoStream(filename, header_size=current_header_size)
                    self.state = self.READY
                except IOError:
                    self.replyRtsp(self.FILE_NOT_FOUND_404, seq[1])

                self.clientInfo['session'] = randint(100000, 999999)
                self.replyRtsp(self.OK_200, seq[1])
                self.clientInfo['rtpPort'] = request[2].split(' ')[3]

        elif requestType == self.PLAY:
            if self.state == self.READY:
                print("processing PLAY\n")
                self.state = self.PLAYING
                self.clientInfo["rtpSocket"] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.replyRtsp(self.OK_200, seq[1])
                self.clientInfo['event'] = threading.Event()
                self.clientInfo['worker'] = threading.Thread(target=self.sendRtp)
                self.clientInfo['worker'].start()

        elif requestType == self.PAUSE:
            if self.state == self.PLAYING:
                print("processing PAUSE\n")
                self.state = self.READY
                if 'event' in self.clientInfo:
                    self.clientInfo['event'].set()
                self.replyRtsp(self.OK_200, seq[1])

        elif requestType == self.TEARDOWN:
            print("processing TEARDOWN\n")
            if 'event' in self.clientInfo:
                self.clientInfo['event'].set()

            self.replyRtsp(self.OK_200, seq[1])
            if 'rtpSocket' in self.clientInfo:
                self.clientInfo['rtpSocket'].close()
    """---------------------------------------------------------"""

    """---------------Chỉnh sửa để update việc chia gói tin -----------------"""

    def sendRtp(self):
        """Gửi RTP với logic phân mảnh (Fragmentation)."""
        # [TỐI ƯU] Giảm payload xuống mức an toàn hơn cho UDP packet
        # Mặc dù UDP cho phép 65k, nhưng python socket đôi khi buffer kém.
        MAX_UDP_PAYLOAD = 20480

        while True:
            if 'event' in self.clientInfo:
                self.clientInfo['event'].wait(0.02)
                if self.clientInfo['event'].isSet(): break

            data = self.clientInfo['videoStream'].nextFrame()

            if data:
                frameNumber = self.clientInfo['videoStream'].frameNbr()
                try:
                    address = self.clientInfo['rtspSocket'][1][0]
                    port = int(self.clientInfo['rtpPort'])

                    data_len = len(data)

                    # LOGIC CHIA NHỎ:
                    start = 0
                    while start < data_len:
                        end = min(start + MAX_UDP_PAYLOAD, data_len)
                        chunk = data[start:end]

                        # Marker = 1 nếu đây là mảnh cuối cùng của frame
                        if end == data_len:
                            marker = 1
                        else:
                            marker = 0

                        self.make_and_send(chunk, frameNumber, marker, address, port)
                        start = end

                except Exception as e:
                    print(f"Send RTP Error: {e}")
                    pass

    # Hàm phụ trợ để đóng gói và gửi
    def make_and_send(self, payload, seqNum, marker, address, port):
        """Đóng gói RTP với Marker bit tùy chỉnh."""
        version = 2
        padding = 0
        extension = 0
        cc = 0
        pt = 26
        ssrc = 0

        rtpPacket = RtpPacket()
        # Chú ý tham số 'marker' được truyền vào đây
        rtpPacket.encode(version, padding, extension, cc, seqNum, marker, pt, ssrc, payload)

        self.clientInfo['rtpSocket'].sendto(rtpPacket.getPacket(), (address, port))

    """--------------------------------------------------------------"""


    def replyRtsp(self, code, seq):
        """Send RTSP reply to the client."""
        if code == self.OK_200:
            # print("200 OK")
            reply = 'RTSP/1.0 200 OK\nCSeq: ' + seq + '\nSession: ' + str(self.clientInfo['session'])

            # [MỚI] Gửi tổng số frame cho Client
            if 'videoStream' in self.clientInfo:
                total_frames = self.clientInfo['videoStream'].getTotalFrames()
                reply += '\nTotalFrames: ' + str(total_frames)

            connSocket = self.clientInfo['rtspSocket'][0]
            connSocket.send(reply.encode())

        # Error messages
        elif code == self.FILE_NOT_FOUND_404:
            print("404 NOT FOUND")
        elif code == self.CON_ERR_500:
            print("500 CONNECTION ERROR")
