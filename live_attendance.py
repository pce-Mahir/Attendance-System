"""
Live Face Recognition Attendance System
========================================
Standalone version - No Firebase required.
Uses local Images/ folder for face recognition.

Controls:
  Q  - Quit
  R  - Reset attendance session
  S  - Save report to CSV
"""

import cv2
import face_recognition
import numpy as np
import os
import json
import time
import csv
from datetime import datetime

# ----------------------------------------------
#  CONFIG
# ----------------------------------------------
IMAGES_DIR      = "Images"
DATA_FILE       = "attendance_data.json"
COOLDOWN_SEC    = 30          # seconds before same person can be marked again
FACE_TOLERANCE  = 0.50        # lower = stricter matching
UNKNOWN_LABEL   = "Unknown"

# UI colours (BGR)
CLR_GREEN   = (0,   220,  80)
CLR_RED     = (0,    60, 220)
CLR_YELLOW  = (0,   200, 255)
CLR_WHITE   = (255, 255, 255)
CLR_BLACK   = (0,     0,   0)
CLR_DARK    = (20,   20,  20)
CLR_ACCENT  = (180,  60, 255)   # purple

# ----------------------------------------------
#  HELPERS
# ----------------------------------------------
def load_known_faces(folder):
    encodings, names = [], []
    if not os.path.isdir(folder):
        print(f"[WARN] Images folder '{folder}' not found.")
        return encodings, names
    for fname in os.listdir(folder):
        if not fname.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        path = os.path.join(folder, fname)
        img  = face_recognition.load_image_file(path)
        encs = face_recognition.face_encodings(img)
        if encs:
            encodings.append(encs[0])
            names.append(os.path.splitext(fname)[0])
            print(f"  Loaded: {fname}")
        else:
            print(f"  No face found in: {fname}")
    return encodings, names


def load_attendance(data_file):
    try:
        with open(data_file) as f:
            return json.load(f)
    except Exception:
        return {}


def save_attendance(data, data_file):
    with open(data_file, "w") as f:
        json.dump(data, f, indent=2)


def export_csv(attendance):
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = f"live_report_{ts}.csv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Name", "Total Attendance", "Last Marked"])
        for name, info in attendance.items():
            w.writerow([name, info.get("total_attendance", 0),
                        info.get("last_attendance", "Never")])
    print(f"[INFO] Report saved to {path}")
    return path


def draw_ui(frame, attendance, last_marked_name, fps, face_count):
    H, W = frame.shape[:2]

    # Top bar
    bar = frame.copy()
    cv2.rectangle(bar, (0, 0), (W, 55), (15, 15, 15), -1)
    cv2.addWeighted(bar, 0.85, frame, 0.15, 0, frame)

    title = "  SMART ATTENDANCE SYSTEM"
    cv2.putText(frame, title, (10, 38),
                cv2.FONT_HERSHEY_DUPLEX, 0.9, CLR_ACCENT, 2, cv2.LINE_AA)

    ts_str = datetime.now().strftime("%d %b %Y  %H:%M:%S")
    cv2.putText(frame, ts_str, (W - 270, 35),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, CLR_WHITE, 1, cv2.LINE_AA)

    # Right panel
    panel_w = 230
    panel_x = W - panel_w - 8
    panel_y = 65

    overlay = frame.copy()
    cv2.rectangle(overlay, (panel_x - 5, panel_y),
                  (W - 5, H - 30), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    cv2.putText(frame, "ATTENDANCE BOARD", (panel_x, panel_y + 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, CLR_ACCENT, 1, cv2.LINE_AA)
    cv2.line(frame, (panel_x, panel_y + 28), (W - 10, panel_y + 28), CLR_ACCENT, 1)

    row_y = panel_y + 50
    sorted_att = sorted(attendance.items(),
                        key=lambda x: x[1].get("total_attendance", 0),
                        reverse=True)
    for name, info in sorted_att:
        count   = info.get("total_attendance", 0)
        is_last = (name == last_marked_name)
        clr     = CLR_GREEN if is_last else CLR_WHITE
        label   = f"{name[:16]:<16} {count:>3}"
        cv2.putText(frame, label, (panel_x, row_y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, clr, 1, cv2.LINE_AA)
        if is_last:
            cv2.putText(frame, "JUST MARKED", (panel_x, row_y + 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.35, CLR_GREEN, 1, cv2.LINE_AA)
            row_y += 14
        row_y += 26
        if row_y > H - 40:
            break

    # Bottom bar
    info_str = f"FPS: {fps:.1f}   Faces: {face_count}   [Q] Quit  [R] Reset  [S] Save CSV"
    cv2.putText(frame, info_str, (10, H - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1, cv2.LINE_AA)


def draw_face_box(frame, top, right, bottom, left, name, confidence, just_marked):
    color     = CLR_GREEN if name != UNKNOWN_LABEL else CLR_RED
    thickness = 2
    length    = 20

    cv2.line(frame, (left,  top),    (left+length,  top),    color, thickness)
    cv2.line(frame, (left,  top),    (left,  top+length),    color, thickness)
    cv2.line(frame, (right, top),    (right-length, top),    color, thickness)
    cv2.line(frame, (right, top),    (right, top+length),    color, thickness)
    cv2.line(frame, (left,  bottom), (left+length,  bottom), color, thickness)
    cv2.line(frame, (left,  bottom), (left,  bottom-length), color, thickness)
    cv2.line(frame, (right, bottom), (right-length, bottom), color, thickness)
    cv2.line(frame, (right, bottom), (right, bottom-length), color, thickness)

    label = f" {name} ({confidence:.0%}) "
    (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
    tag_y = top - 10 if top > 30 else bottom + 25
    cv2.rectangle(frame, (left, tag_y - lh - 4), (left + lw, tag_y + 4), color, -1)
    cv2.putText(frame, label, (left, tag_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, CLR_BLACK, 1, cv2.LINE_AA)

    if just_marked:
        cv2.putText(frame, "ATTENDANCE MARKED!", (left, tag_y - lh - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, CLR_YELLOW, 2, cv2.LINE_AA)


# ----------------------------------------------
#  MAIN
# ----------------------------------------------
def main():
    print("=" * 50)
    print("  Live Face Recognition Attendance System")
    print("=" * 50)
    print(f"\nLoading known faces from '{IMAGES_DIR}/'...")

    known_encodings, known_names = load_known_faces(IMAGES_DIR)
    if not known_encodings:
        print("\n[WARN] No known faces loaded!")
        print(f"  Place student images (name.jpg) in '{IMAGES_DIR}/' folder.")
        print("  Running in DETECT-ONLY mode.\n")

    attendance = load_attendance(DATA_FILE)
    for name in known_names:
        if name not in attendance:
            attendance[name] = {"total_attendance": 0, "last_attendance": ""}

    print(f"\n{len(known_names)} person(s): {', '.join(known_names) or 'None'}")
    print("\nOpening webcam... Press Q to quit.")
    print("=" * 50)

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    if not cap.isOpened():
        print("[ERROR] Cannot open webcam!")
        return

    cooldowns      = {}
    just_marked    = {}
    last_marked_nm = ""
    prev_time      = time.time()
    process_every  = 2
    frame_count    = 0
    fps            = 0.0
    cached_results = []

    print("\n[LIVE] Webcam is active!\n")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Failed to read frame.")
            break

        frame_count += 1
        now  = time.time()
        fps  = 1.0 / (now - prev_time + 1e-9)
        prev_time = now

        if frame_count % process_every == 0:
            small = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
            rgb   = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

            locs  = face_recognition.face_locations(rgb, model="hog")
            encs  = face_recognition.face_encodings(rgb, locs)

            cached_results = []
            for enc, (t, r, b, l) in zip(encs, locs):
                t, r, b, l = t*4, r*4, b*4, l*4
                name       = UNKNOWN_LABEL
                confidence = 0.0

                if known_encodings:
                    distances = face_recognition.face_distance(known_encodings, enc)
                    best_idx  = int(np.argmin(distances))
                    best_dist = distances[best_idx]
                    if best_dist < FACE_TOLERANCE:
                        name       = known_names[best_idx]
                        confidence = 1.0 - best_dist

                if name != UNKNOWN_LABEL:
                    last_t = cooldowns.get(name, 0)
                    if (now - last_t) >= COOLDOWN_SEC:
                        cooldowns[name] = now
                        attendance[name]["total_attendance"] += 1
                        attendance[name]["last_attendance"]   = \
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        save_attendance(attendance, DATA_FILE)
                        just_marked[name] = True
                        last_marked_nm    = name
                        print(f"  MARKED: {name}  (Total: {attendance[name]['total_attendance']})")
                    else:
                        just_marked[name] = False

                cached_results.append((t, r, b, l, name, confidence))

        for (t, r, b, l, name, conf) in cached_results:
            draw_face_box(frame, t, r, b, l, name, conf, just_marked.get(name, False))

        draw_ui(frame, attendance, last_marked_nm, fps, len(cached_results))

        cv2.imshow("Smart Attendance System - Live", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q') or key == 27:
            break
        elif key == ord('r'):
            print("[INFO] Session reset.")
            cooldowns.clear()
            just_marked.clear()
            last_marked_nm = ""
        elif key == ord('s'):
            export_csv(attendance)

    cap.release()
    cv2.destroyAllWindows()
    save_attendance(attendance, DATA_FILE)

    print("\n" + "=" * 50)
    print("  Final Attendance Summary")
    print("=" * 50)
    for name, info in attendance.items():
        print(f"  {name:<20} {info['total_attendance']:>5}   {info.get('last_attendance','Never')}")
    print("=" * 50)
    print("Saved to:", DATA_FILE)


if __name__ == "__main__":
    main()
