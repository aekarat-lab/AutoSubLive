import cv2

class VideoEngine:
    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)

    def read_frame(self):
        if not self.cap.isOpened():
            return None
        ret, frame = self.cap.read()
        if not ret:
            return None
        return frame

    def release(self):
        self.cap.release()

