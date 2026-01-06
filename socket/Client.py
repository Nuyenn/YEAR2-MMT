from tkinter import *
import tkinter.messagebox
import tkinter.messagebox as tkMessageBox
from PIL import Image, ImageTk
import socket, threading, sys, traceback, os
import io
from random import randint
import time

from RtpPacket import RtpPacket

CACHE_FILE_NAME = "cache-"
CACHE_FILE_EXT = ".jpg"


class Client:
    INIT = 0
    READY = 1
    PLAYING = 2
    state = INIT

    SETUP = 0
    SETUP_HD = 4  # Định nghĩa ID cho lệnh HD
    PLAY = 1
    PAUSE = 2
    TEARDOWN = 3

    #  set cứng 500 nữa và  sẽ cập nhật từ Server
    ESTIMATED_TOTAL_FRAME = 500

    # Initiation..
    def __init__(self, master, serveraddr, serverport, rtpport, filename):
        self.master = master
        self.master.protocol("WM_DELETE_WINDOW", self.handler)
        self.createWidgets()
        self.serverAddr = serveraddr
        self.serverPort = int(serverport)
        self.rtpPort = int(rtpport)
        self.fileName = filename

        # [MỚI] Biến kiểm soát chế độ HD
        self.is_hd = False
        self.auto_switch = False
        self.is_switching = False  # [MỚI] Cờ bảo vệ khi chuyển đổi

        # Các biến để điều khiển:
        self.rtspSeq = 0
        self.sessionId = 0
        self.requestSent = -1
        self.teardownAcked = 0
        self.connectToServer()

        # [QUAN TRỌNG] Tách biệt frame đang hiển thị và frame mới nhất tải về
        self.displayFrameNbr = 0  # Frame đang hiển thị trên màn hình (Thanh đỏ)
        self.maxBufferedFrame = 0  # Frame lớn nhất đã tải về (Thanh Bạc)
        self.frameNbr = 0
        #self.ESTIMATED_TOTAL_FRAME = 500 # tổng số frame của video
        # [MỚI] Kho lưu trữ Frame trong RAM (thay vì lưu file cache-xx.jpg)
        self.frame_cache = {}
        self.rtpSocket = None
        # Biến để kiểm soát thread hiển thị
        # [MỚI] Biến kiểm soát xem Server có đang gửi dữ liệu không
        self.is_server_sending = False

        # [MỚI] Bộ đệm để ghép các mảnh gói tin
        self.temp_buffer = b""
        self.createWidgets()

    def createWidgets(self):
        """Build GUI."""
        # Create Setup button: Gửi RTSP SETUP để bắt đầu phiên RTSP với server.
        self.setup = Button(self.master, width=20, padx=3, pady=3)
        self.setup["text"] = "Setup"
        self.setup["command"] = self.setupMovie
        self.setup.grid(row=1, column=0, padx=2, pady=2)

        # Create Play button: au khi đã SETUP xong, Play sẽ: Mở thread nhận RTP packets, Gửi request PLAY đến server.
        self.start = Button(self.master, width=20, padx=3, pady=3)
        self.start["text"] = "Play"
        self.start["command"] = self.playMovie
        self.start.grid(row=1, column=1, padx=2, pady=2)

        # Create Pause button: Gửi request PAUSE đến server (tạm dừng gửi gói RTP)
        self.pause = Button(self.master, width=20, padx=3, pady=3)
        self.pause["text"] = "Pause"
        self.pause["command"] = self.pauseMovie
        self.pause.grid(row=1, column=2, padx=2, pady=2)

        # Create Teardown button: gọi exitClient(), Gửi TEARDOWN → hủy phiên RTSP, đóng socket, xoá cache.
        self.teardown = Button(self.master, width=20, padx=3, pady=3)
        self.teardown["text"] = "Teardown"
        self.teardown["command"] = self.exitClient
        self.teardown.grid(row=1, column=3, padx=2, pady=2)

        """---------------Nút chuyển đổi SD/HD-----------------------"""
        # [MỚI] Nút chuyển đổi SD/HD
        # [SỬA VỊ TRÍ] Nút chuyển đổi SD/HD nằm DƯỚI nút Pause (Row 2, Column 2)
        self.btn_quality = Button(self.master, width=15, padx=3, pady=3, bg="#DDDDDD")
        self.btn_quality["text"] = "Switch to HD"
        self.btn_quality["command"] = self.switchQuality
        self.btn_quality.grid(row=2, column=2, padx=2, pady=2)
        """----------------------------------------------------------"""

        """--------Thêm thanh trượt ----------------------------------"""
        # --- THANH TIẾN TRÌNH (CANVAS) ---
        self.pbar_width = 600
        self.pbar_height = 12
        self.progressBar = Canvas(self.master, width=self.pbar_width, height=self.pbar_height, bg="#444444",
                                  highlightthickness=0)
        self.progressBar.grid(row=3, column=0, columnspan=4, padx=5, pady=10)


        # [MỚI] Thanh màu BẠC (Buffer/Download) - Nằm dưới thanh đỏ
        self.bufferFill = self.progressBar.create_rectangle(0, 0, 0, self.pbar_height, fill="#C0C0C0", outline="")

        # Thanh màu ĐỎ (Playback) - Nằm trên thanh bạc
        self.progressFill = self.progressBar.create_rectangle(0, 0, 0, self.pbar_height, fill="#FF0000", outline="")

        # Bán kính nút tròn thumb
        self.thumb_radius = 8

        # Thumb lúc đầu, nằm ngoài màn hình (sẽ di chuyển khi cập nhật)
        self.thumb = self.progressBar.create_oval(
            -self.thumb_radius, -self.thumb_radius,
            self.thumb_radius, self.thumb_radius,
            fill="#FFFF00", outline="#000000", width=1
        )

        # Gán sự kiện Click chuột trái vào thanh này
        self.progressBar.bind("<Button-1>", self.onProgressClick)
        """--------------------------------------------------------- """

        # Create a label to display the movie: Nhãn này sẽ chứa ảnh (frame video), Hàm updateMovie() sẽ thay đổi ảnh liên tục để tạo hiệu ứng video.
        #self.label = Label(self.master,height=19)
        #self.label.grid(row=0, column=0, columnspan=4, sticky=W + E + N + S, padx=5, pady=5)

        # Row 0 - Màn hình Video
        self.label = Label(self.master)
        self.label.grid(row=0, column=0, columnspan=4, padx=5, pady=5)

        # Thêm label thời gian
        self.currentTimeLabel = Label(self.master, text="00:00", font=("Arial", 9))
        self.currentTimeLabel.grid(row=4, column=0, sticky=W, padx=5)

        self.totalTimeLabel = Label(self.master, text="00:00", font=("Arial", 9))
        self.totalTimeLabel.grid(row=4, column=3, sticky=E, padx=5)

    """----------------2 hàm mới để hỗ trợ chuyển đổi SD/HD-------------"""

    # [MỚI] Hàm xử lý chuyển đổi chất lượng (Reset từ đầu)
    def switchQuality(self):
        """Chuyển đổi SD/HD: Hỏi -> Reset -> Play."""
        target_mode = "HD" if not self.is_hd else "SD"
        if not tkMessageBox.askyesno("Confirm ", f"Switch to {target_mode} and replay ?"):
            return

        # [QUAN TRỌNG] Bật cờ switching để chặn Teardown giết chết UI Loop
        self.is_switching = True
        self.sendRtspRequest(self.TEARDOWN)

        self.is_hd = not self.is_hd
        if self.is_hd:
            self.btn_quality["text"] = "Switch to SD"
            self.btn_quality["bg"] = "#88FF88"
        else:
            self.btn_quality["text"] = "Switch to HD"
            self.btn_quality["bg"] = "#DDDDDD"

        # Reset Data
        self.frame_cache.clear()
        self.temp_buffer = b""  # Reset bộ đệm mảnh vỡ
        self.displayFrameNbr = 0
        self.maxBufferedFrame = 0
        self.rtspSeq = 0
        self.sessionId = 0
        self.requestSent = -1
        # Lưu ý: Không reset teardownAcked ở đây, để dành cho hàm reconnect
        self.is_server_sending = False
        self.state = self.INIT
        self.auto_switch = True

        # Reset UI
        self.progressBar.coords(self.bufferFill, 0, 0, 0, self.pbar_height)
        self.progressBar.coords(self.progressFill, 0, 0, 0, self.pbar_height)
        self.label.configure(image='')

        # Đổi Port mới
        self.rtpPort = randint(10000, 20000)

        # Đợi 200ms để server đóng kết nối cũ
        self.master.after(200, self.reconnect_and_play)

    def reconnect_and_play(self):
        """Kết nối lại sau khi switch."""
        self.teardownAcked = 0  # Reset cờ Teardown để UI Loop chạy lại
        self.is_switching = False  # Tắt cờ switching

        self.connectToServer()
        if self.is_hd:
            self.sendRtspRequest(self.SETUP_HD)
        else:
            self.sendRtspRequest(self.SETUP)

    """----------------------------------------------------------------"""

    # xử lý khi người dùng bấm nút SETUP, Chỉ được SETUP khi đang ở trạng thái INIT (chưa kết nối RTSP).
    def setupMovie(self):
        if self.state == self.INIT:
            if self.is_hd:
                self.sendRtspRequest(self.SETUP_HD)
            else:
                self.sendRtspRequest(self.SETUP)


    """------------Chỉnh sửa hàm exit để xóa tất cả frame cache--------------------"""
    def exitClient(self):
        self.sendRtspRequest(self.TEARDOWN)
        self.master.destroy()
    """-----------------------------------------------------------------------------"""


    # Xử lí khi nhấn nút pause, chỉ pause được nếu đang PLaying
    def pauseMovie(self):
        if self.state == self.PLAYING:
            # [SỬA QUAN TRỌNG] "Fake Pause"
            # Chỉ chuyển trạng thái Client sang READY để dừng vẽ hình (thanh đỏ dừng)
            # NHƯNG KHÔNG GỬI lệnh PAUSE lên Server. Server vẫn tiếp tục gửi data (thanh bạc chạy).
            self.state = self.READY

    """===============Xử lí 2 luồng cho catching==================="""
    # Xử lí khi nhấn nút Play
    def playMovie(self):
        if self.state == self.READY:
            # Nếu Server chưa bắt đầu gửi (lần đầu bấm Play), thì kích hoạt luồng nhận tin
            if not self.is_server_sending:
                threading.Thread(target=self.listenRtp).start()
                self.playEvent = threading.Event()
                self.playEvent.clear()
                self.sendRtspRequest(self.PLAY)
                self.is_server_sending = True

            # Nếu Server đang gửi ngầm rồi (do Fake Pause), ta chỉ cần chuyển trạng thái UI
            self.state = self.PLAYING

            # Kích hoạt vòng lặp hiển thị UI (chỉ gọi 1 lần để tránh chồng chéo)
            # Dùng một cờ để kiểm tra xem UI loop đã chạy chưa
            if not hasattr(self, 'ui_loop_running') or not self.ui_loop_running:
                self.ui_loop_running = True
                self.run_ui_loop()

    def run_ui_loop(self):
        if self.teardownAcked == 1 and not self.is_switching:
            self.ui_loop_running = False
            return

        # [FIX LỖI CHIA CHO 0 TUYỆT ĐỐI]
        total_frames = self.ESTIMATED_TOTAL_FRAME if self.ESTIMATED_TOTAL_FRAME > 0 else 1

        if self.ESTIMATED_TOTAL_FRAME > 0:
            ratio_buf = self.maxBufferedFrame / total_frames
            if ratio_buf > 1: ratio_buf = 1
            width_buf = self.pbar_width * ratio_buf
            self.progressBar.coords(self.bufferFill, 0, 0, width_buf, self.pbar_height)

        if self.state == self.PLAYING:
            next_frame = self.displayFrameNbr + 1

            # [LOGIC CHỐNG KẸT VIDEO - MẠNH HƠN]
            if next_frame in self.frame_cache:
                self.displayFrameNbr = next_frame
                self.update_image_on_screen(self.displayFrameNbr)
            else:
                # Tìm frame gần nhất trong tương lai
                sorted_frames = sorted(self.frame_cache.keys())
                if sorted_frames:
                    # Lấy danh sách các frame lớn hơn frame hiện tại
                    future_frames = [f for f in sorted_frames if f > next_frame]

                    if future_frames:
                        min_available = future_frames[0]
                        # Nếu frame tiếp theo bị mất, nhảy cóc luôn tới frame có sẵn gần nhất
                        print(f"[AUTO JUMP] Lost {next_frame}. Jumping to {min_available}")
                        self.displayFrameNbr = min_available
                        self.update_image_on_screen(self.displayFrameNbr)
                    # Nếu không có frame tương lai (đang buffer ở cuối video), giữ nguyên

            ratio_play = self.displayFrameNbr / total_frames
            if ratio_play > 1: ratio_play = 1
            width_play = self.pbar_width * ratio_play
            self.progressBar.coords(self.progressFill, 0, 0, width_play, self.pbar_height)

            x_center = width_play
            r = self.thumb_radius
            self.progressBar.coords(self.thumb, x_center - r, (self.pbar_height / 2) - r, x_center + r,
                                    (self.pbar_height / 2) + r)

        self.currentTimeLabel.config(text=self.frame_to_time(self.displayFrameNbr))
        self.totalTimeLabel.config(text=self.frame_to_time(self.ESTIMATED_TOTAL_FRAME))

        self.master.after(20, self.run_ui_loop)

    def update_image_on_screen(self, frameNumber):
        if frameNumber in self.frame_cache:
            try:
                image_data = self.frame_cache[frameNumber]
                image = Image.open(io.BytesIO(image_data))

                # --- SỬA ĐỔI Ở ĐÂY ---
                # Cố định cứng kích thước hiển thị (Width x Height)
                # Kích thước này sẽ không đổi dù là SD hay HD -> Giao diện không bị nhảy
                FIXED_WIDTH = 600
                FIXED_HEIGHT = 400

                # Dùng Image.Resampling.LANCZOS để ảnh mịn hơn khi co giãn
                # (Nếu thư viện Pillow cũ quá thì dùng Image.ANTIALIAS)
                try:
                    resample_mode = Image.Resampling.LANCZOS
                except AttributeError:
                    resample_mode = Image.ANTIALIAS

                image = image.resize((FIXED_WIDTH, FIXED_HEIGHT), resample_mode)
                # ---------------------

                photo = ImageTk.PhotoImage(image)
                self.label.configure(image=photo)
                self.label.image = photo
            except:
                pass
    """=========================================================------------------------"""

    """---------------------------Chỉnh sửa để thêm thanh trượt và logic tái tạo gói tin thành Frame----------------------------- """

    def listenRtp(self):
        """Nhận RTP packet, tái tạo Frame và in thông báo tải về."""

        current_assembling_seq = -1

        while True:
            try:
                # Buffer size an toàn
                data = self.rtpSocket.recv(65536)
                if data:
                    rtpPacket = RtpPacket()
                    rtpPacket.decode(data)

                    currSeq = rtpPacket.seqNum()
                    marker = rtpPacket.getMarker()
                    payload = rtpPacket.getPayload()

                    # Nếu Seq thay đổi đột ngột -> Reset buffer mảnh vỡ cũ
                    if currSeq != current_assembling_seq:
                        self.temp_buffer = b""
                        current_assembling_seq = currSeq

                    # Gom mảnh vỡ
                    self.temp_buffer += payload

                    # --- ĐÂY LÀ CHỖ QUAN TRỌNG ---
                    # Kiểm tra Marker = 1 (Tức là mảnh cuối cùng hoặc gói duy nhất của Frame)
                    if marker == 1:
                        # 1. Lưu vào cache
                        if currSeq not in self.frame_cache:
                            self.frame_cache[currSeq] = self.temp_buffer

                        # 2. Cập nhật Frame lớn nhất đã tải
                        if currSeq > self.maxBufferedFrame:
                            self.maxBufferedFrame = currSeq

                        # 3. [MỚI] IN RA TERMINAL
                        # In ra frame hiện tại kèm trạng thái mode (SD/HD)
                        mode_str = "HD" if self.is_hd else "SD"
                        print(f"[{mode_str}] Downloaded Frame: {currSeq} | Buffer Size: {len(self.temp_buffer)} bytes")

                        # 4. Reset bộ đệm và seq
                        self.temp_buffer = b""
                        current_assembling_seq = -1

            except OSError:
                break
            except Exception as e:
                print(f"RTP Exception: {e}")
                if self.teardownAcked == 1:
                    break
                break

    """---------------Hàm mới để xử lí click thanh trượt ---------------------------------------- """

    def onProgressClick(self, event):
        """Xử lý click tua (Seek)."""
        if not self.frame_cache:
            return

        click_x = event.x
        percent = click_x / self.pbar_width
        target_frame = int(percent * self.ESTIMATED_TOTAL_FRAME)

        # Chỉ tua được đến vùng đã tải (vùng màu bạc)
        if target_frame > self.maxBufferedFrame:
            target_frame = self.maxBufferedFrame

        # Cập nhật con trỏ hiển thị
        self.displayFrameNbr = target_frame

        # Vẽ ngay lập tức vị trí thanh đỏ mới
        ratio_play = self.displayFrameNbr / self.ESTIMATED_TOTAL_FRAME
        width_play = self.pbar_width * ratio_play
        self.progressBar.coords(self.progressFill, 0, 0, width_play, self.pbar_height)

        # Cập nhật thumb ngay lập tức
        x_center = width_play
        y_center = self.pbar_height / 2
        r = self.thumb_radius
        self.progressBar.coords(
            self.thumb,
            x_center - r, y_center - r,
            x_center + r, y_center + r
        )

        # Tìm và hiển thị ảnh gần nhất
        loaded_frames = sorted(self.frame_cache.keys())
        closest_frame = min(loaded_frames, key=lambda x: abs(x - target_frame))
        self.update_image_on_screen(closest_frame)

        print(f"Seek to frame: {closest_frame}")

    """--------------------------------------------------------------------------------------"""


    """-------------------------Sửa lại để thêm tham số frameNumber------------------------------------
        def writeFrame(self, data, frameNumber):
        Write the received frame to a temp image file. Return the image file.
        # Lưu file dạng cache-session-frameNumber.jpg
        cachename = CACHE_FILE_NAME + str(self.sessionId) + "-" + str(frameNumber) + CACHE_FILE_EXT
        file = open(cachename, "wb")
        file.write(data)
        file.close()
        return cachename"""

    """-------------------------------------------------------------------------------------------"""



    """------------------------------Cập nhật thanh đỏ------------------------------------ """
    # hiển thị frame mới lên GUI.
    # [SỬA] Hàm này nhận imageBytes thay vì tên file
    """def updateMovie(self, frameNumber):
        Cập nhật hình ảnh lên màn hình.
        if frameNumber in self.frame_cache:
            try:
                image_data = self.frame_cache[frameNumber]
                image = Image.open(io.BytesIO(image_data))
                photo = ImageTk.PhotoImage(image)

                self.label.configure(image=photo, height=288)
                self.label.image = photo

                # Cập nhật các thanh tiến trình
                self.updateProgressBars()

            except Exception as e:
                print(f"Error updateMovie: {e}")
    """"----------------------------------------------------------------------"""


    # tạo socket TCP kết nối với RTSP server.
    def connectToServer(self):
        # [QUAN TRỌNG] Tạo mới socket object mỗi lần connect để tránh lỗi
        self.rtspSocket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.rtspSocket.connect((self.serverAddr, self.serverPort))
        except:
            tkMessageBox.showwarning('Connection Failed', 'Connection to \'%s\' failed.' % self.serverAddr)


    """----------Chỉnh sửa hàm cho 2 chế độ HD/SD----------------------------"""

    def sendRtspRequest(self, requestCode):
        # Chỉ xử lý các trường hợp cơ bản, không còn Hot Swap
        if (requestCode == self.SETUP or requestCode == self.SETUP_HD) and self.state == self.INIT:
            threading.Thread(target=self.recvRtspReply).start()
            self.rtspSeq += 1
            cmd = "SETUP_HD" if requestCode == self.SETUP_HD else "SETUP"
            request = f"{cmd} {self.fileName} RTSP/1.0\r\n"
            request += f"CSeq: {self.rtspSeq}\r\n"
            request += f"Transport: RTP/UDP; client_port= {self.rtpPort}\r\n"
            self.requestSent = requestCode

        elif requestCode == self.PLAY and self.state == self.READY:
            self.rtspSeq += 1
            request = "PLAY " + self.fileName + " RTSP/1.0\r\n"
            request += "CSeq: " + str(self.rtspSeq) + "\r\n"
            request += "Session: " + str(self.sessionId) + "\r\n"
            self.requestSent = self.PLAY

        elif requestCode == self.PAUSE and self.state == self.PLAYING:
            self.rtspSeq += 1
            request = "PAUSE " + self.fileName + " RTSP/1.0\r\n"
            request += "CSeq: " + str(self.rtspSeq) + "\r\n"
            request += "Session: " + str(self.sessionId) + "\r\n"
            self.requestSent = self.PAUSE

        elif requestCode == self.TEARDOWN:
            self.rtspSeq += 1
            request = "TEARDOWN " + self.fileName + " RTSP/1.0\r\n"
            request += "CSeq: " + str(self.rtspSeq) + "\r\n"
            request += "Session: " + str(self.sessionId) + "\r\n"
            self.requestSent = self.TEARDOWN
        else:
            return

        try:
            self.rtspSocket.send(request.encode())
            print('\nData sent:\n' + request)
        except:
            print("Failed to send RTSP request.")
    """-----------------------------------------------"""

    def recvRtspReply(self):
        while True:
            try:
                reply = self.rtspSocket.recv(1024)
                if reply: self.parseRtspReply(reply.decode("utf-8"))

                # Chỉ đóng socket nếu Teardown thật sự (không phải đang switch)
                if self.requestSent == self.TEARDOWN and not self.is_switching:
                    try:
                        self.rtpSocket.shutdown(socket.SHUT_RDWR)
                        self.rtpSocket.close()
                    except:
                        pass
                    break
            except:
                break

    """-----------Sửa đổi cho phản hồi của SD/HD-----------"""

    def parseRtspReply(self, data):
        lines = data.split('\n')
        seqNum = int(lines[1].split(' ')[1])
        if seqNum == self.rtspSeq:
            session = int(lines[2].split(' ')[1])
            if self.sessionId == 0: self.sessionId = session
            if self.sessionId == session:
                if int(lines[0].split(' ')[1]) == 200:
                    if self.requestSent == self.SETUP or self.requestSent == self.SETUP_HD:
                        self.state = self.READY
                        self.openRtpPort()
                        for line in lines:
                            if "TotalFrames:" in line:
                                self.ESTIMATED_TOTAL_FRAME = int(line.split(":")[1].strip())

                        if self.auto_switch:
                            self.playMovie()
                            self.auto_switch = False

                    elif self.requestSent == self.TEARDOWN:
                        self.state = self.INIT
                        # Chỉ set cờ Teardown nếu không phải đang Switch
                        if not self.is_switching:
                            self.teardownAcked = 1
                        self.is_server_sending = False
    """------------------------------------------------------------------------"""

    """-------------------Hàm chuyển frame sang thời gian--------------"""
    def frame_to_time(self, frame):
        fps = 25  # Hoặc theo FPS video thật
        total_seconds = frame // fps
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        return f"{minutes:02d}:{seconds:02d}"
    """=========================================================="""


    def openRtpPort(self):
        self.rtpSocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        # --- BẮT BUỘC THÊM DÒNG NÀY CHO HD ---
        # Tăng bộ đệm nhận lên 5MB để chứa video HD mượt mà
        self.rtpSocket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 5 * 1024 * 1024)
        # -------------------------------------

        self.rtpSocket.settimeout(0.5)
        try:
            self.rtpSocket.bind(('', self.rtpPort))
        except:
            tkMessageBox.showwarning('Unable to Bind', 'Unable to bind PORT=%d' % self.rtpPort)

    def handler(self):
        self.pauseMovie()
        if tkMessageBox.askokcancel("Quit?", "Are you sure you want to quit?"):
            self.exitClient()
        else:
            self.playMovie()

