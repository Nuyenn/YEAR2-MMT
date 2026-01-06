import sys
from time import time


class RtpPacket:
    header = bytearray(12)

    def __init__(self):
        pass

    def encode(self, version, padding, extension, cc, seqnum, marker, pt, ssrc, payload):
        """Encode the RTP packet with Header fields and Payload."""
        timestamp = int(time())
        self.header = bytearray(12)

        # Byte 0: V(2) P(1) X(1) CC(4)
        self.header[0] = (version << 6) | (padding << 5) | (extension << 4) | cc

        # Byte 1: M(1) PT(7)  <-- ĐÂY LÀ CHỖ QUAN TRỌNG NHẤT
        # Marker bit dùng để đánh dấu gói tin cuối cùng của một Frame
        self.header[1] = (marker << 7) | pt

        # Byte 2,3: Sequence Number
        self.header[2] = (seqnum >> 8) & 0xFF
        self.header[3] = seqnum & 0xFF

        # Byte 4,5,6,7: Timestamp
        self.header[4] = (timestamp >> 24) & 0xFF
        self.header[5] = (timestamp >> 16) & 0xFF
        self.header[6] = (timestamp >> 8) & 0xFF
        self.header[7] = timestamp & 0xFF

        # Byte 8,9,10,11: SSRC
        self.header[8] = (ssrc >> 24) & 0xFF
        self.header[9] = (ssrc >> 16) & 0xFF
        self.header[10] = (ssrc >> 8) & 0xFF
        self.header[11] = ssrc & 0xFF

        self.payload = payload

    def decode(self, byteStream):
        """Decode the RTP packet."""
        self.header = bytearray(byteStream[:12])
        self.payload = byteStream[12:]

    def version(self):
        return int(self.header[0] >> 6)

    def seqNum(self):
        """Return sequence (frame) number."""
        seqNum = self.header[2] << 8 | self.header[3]
        return int(seqNum)

    def getMarker(self):
        """Trả về giá trị của bit Marker (0 hoặc 1)."""
        return (self.header[1] >> 7) & 1

    def getPayload(self):
        """Return payload."""
        return self.payload

    def getPacket(self):
        """Return RTP packet."""
        return self.header + self.payload