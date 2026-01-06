class VideoStream:
    # [SỬA] Thêm tham số header_size vào __init__
    def __init__(self, filename, header_size=5):
        self.filename = filename
        self.header_size = header_size  # Lưu lại kích thước header (5 hoặc 10)
        try:
            self.file = open(filename, 'rb')
        except:
            raise IOError
        self.frameNum = 0
        # Tính tổng số frame ngay khi khởi tạo
        self.totalFrames = self.calNumFrames()

    def nextFrame(self):
        """Get next frame."""
        # [SỬA] Dùng self.header_size thay vì số cứng
        data = self.file.read(self.header_size)
        if data:
            try:
                framelength = int(data)
                data = self.file.read(framelength)
                self.frameNum += 1
            except ValueError:
                return None
        return data

    def frameNbr(self):
        """Get frame number."""
        return self.frameNum

    """---------- 2 Hàm mới để tính tổng frame video--------------"""

    def getTotalFrames(self):
        """Trả về tổng số frame đã tính toán."""
        return self.totalFrames

    def calNumFrames(self):
        """Quét toàn bộ file để đếm tổng số frame."""
        count = 0
        current_pos = self.file.tell()
        self.file.seek(0)
        while True:
            try:
                # [SỬA] Dùng self.header_size
                data = self.file.read(self.header_size)
                # Kiểm tra độ dài dữ liệu đọc được có đủ header không
                if not data or len(data) < self.header_size:
                    break
                framelength = int(data)
                self.file.seek(framelength, 1)
                count += 1
            except:
                break
        self.file.seek(current_pos)
        return count

    def fastForward(self, target_frame):
        """Tua nhanh."""
        self.file.seek(0)
        self.frameNum = 0
        while self.frameNum < target_frame:
            # [SỬA] Dùng self.header_size
            data = self.file.read(self.header_size)
            if data:
                try:
                    framelength = int(data)
                    self.file.seek(framelength, 1)
                    self.frameNum += 1
                except ValueError: break
            else: break
    """------------------------------------------------------------------"""