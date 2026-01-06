import cv2
import os


def convert_video_to_mjpeg(input_video, output_mjpeg):
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        print(f"Error: Cannot open video file {input_video}")
        return

    with open(output_mjpeg, 'wb') as f:
        frame_count = 0
        while True:
            ret, frame = cap.read()
            if not ret: break

            # Encode ảnh (Quality 50 để giảm dung lượng, tăng lên 80-90 nếu muốn đẹp hơn)
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 50]
            result, encimg = cv2.imencode('.jpg', frame, encode_param)

            if result:
                data = encimg.tobytes()
                size = len(data)

                # [QUAN TRỌNG] Tăng Header lên 10 bytes để chứa frame HD lớn
                f.write(f"{size:010d}".encode())

                f.write(data)
                frame_count += 1

                if frame_count % 100 == 0:
                    print(f"Converted {frame_count} frames...")

    cap.release()
    print(f"Done! Saved {frame_count} frames to {output_mjpeg}")


if __name__ == "__main__":
    # Đổi tên file của bạn ở đây
    convert_video_to_mjpeg("inputHD.mjpeg", "movieHD.Mjpeg")