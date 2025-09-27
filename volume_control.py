import cv2
import mediapipe as mp
import math
import numpy as np
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

# --- Setup --- 
devices = AudioUtilities.GetSpeakers()
interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
volume = cast(interface, POINTER(IAudioEndpointVolume))
vol_range = volume.GetVolumeRange()
min_vol = vol_range[0]
max_vol = vol_range[1]

mp_hands = mp.solutions.hands
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7, min_tracking_confidence=0.7)
mp_draw = mp.solutions.drawing_utils

cap = cv2.VideoCapture(0)
cap.set(3, 1280)
cap.set(4, 720)

# --- Variables for Smoothing and Mute State ---
SMOOTH_FACTOR = 0.2
smoothed_vol = 0
is_muted = False
mute_cooldown = 15
mute_cooldown_counter = 0

def detect_fist(hand_landmarks):
    """A simple heuristic to detect a fist."""
    finger_tips_ids = [8, 12, 16, 20]
    finger_pip_ids = [6, 10, 14, 18]
    for i in range(4):
        tip = hand_landmarks.landmark[finger_tips_ids[i]]
        pip = hand_landmarks.landmark[finger_pip_ids[i]]
        if tip.y < pip.y:
            return False
    return True

# --- Main Loop ---
while True:
    success, img = cap.read()
    if not success:
        continue
    img = cv2.flip(img, 1)
    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    results = hands.process(img_rgb)

    if mute_cooldown_counter > 0:
        mute_cooldown_counter -= 1

    if results.multi_hand_landmarks:
        my_hand = results.multi_hand_landmarks[0]
        mp_draw.draw_landmarks(img, my_hand, mp_hands.HAND_CONNECTIONS)

        is_fist_detected = detect_fist(my_hand)

        if is_fist_detected and mute_cooldown_counter == 0:
            is_muted = not is_muted
            volume.SetMute(is_muted, None)
            mute_cooldown_counter = mute_cooldown
            print("Mute Toggled:", is_muted)
            
        elif not is_fist_detected:
            landmark_list = []
            for id, lm in enumerate(my_hand.landmark):
                h, w, c = img.shape
                cx, cy = int(lm.x * w), int(lm.y * h)
                landmark_list.append([id, cx, cy])

            x1, y1 = landmark_list[4][1], landmark_list[4][2] # Thumb tip
            x2, y2 = landmark_list[8][1], landmark_list[8][2] # Index tip
            length = math.hypot(x2 - x1, y2 - y1)
            
            # --- VISUAL FEEDBACK FOR PINCH GESTURE (ADDED BACK) ---
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            cv2.circle(img, (x1, y1), 15, (255, 0, 255), cv2.FILLED)
            cv2.circle(img, (x2, y2), 15, (255, 0, 255), cv2.FILLED)
            cv2.line(img, (x1, y1), (x2, y2), (255, 0, 255), 3)
            cv2.circle(img, (cx, cy), 15, (255, 0, 255), cv2.FILLED)
            # --- END OF ADDED LINES ---
            
            vol_target = np.interp(length, [30, 300], [min_vol, max_vol])
            smoothed_vol = SMOOTH_FACTOR * vol_target + (1 - SMOOTH_FACTOR) * smoothed_vol
            
            if not is_muted:
                volume.SetMasterVolumeLevel(smoothed_vol, None)
            
            vol_percent = np.interp(smoothed_vol, [min_vol, max_vol], [0, 100])
            vol_bar = np.interp(smoothed_vol, [min_vol, max_vol], [400, 150])
            
            bar_color = (255, 0, 0)
            if is_muted:
                bar_color = (0, 0, 255)
            if length < 30:
                cv2.circle(img, (cx, cy), 15, (0, 255, 0), cv2.FILLED)

            cv2.rectangle(img, (50, 150), (85, 400), bar_color, 3)
            cv2.rectangle(img, (50, int(vol_bar)), (85, 400), bar_color, cv2.FILLED)
            cv2.putText(img, f'{int(vol_percent)} %', (40, 450), cv2.FONT_HERSHEY_COMPLEX, 1, bar_color, 3)
            
            mute_status = "Muted" if is_muted else "Active"
            cv2.putText(img, f"Status: {mute_status}", (40, 50), cv2.FONT_HERSHEY_PLAIN, 2, bar_color, 2)

    cv2.imshow("Gesture Volume Control", img)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()