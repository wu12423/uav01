#!/usr/bin/env python3
import argparse
import json
import time

import cv2
import rospy
from cv_bridge import CvBridge
from sensor_msgs.msg import Image
from std_msgs.msg import String


def image_node(args):
    """发布测试图像。"""
    rospy.init_node("baseline_image")

    pub = rospy.Publisher(
        "/baseline/image", Image, queue_size=1
    )

    img = cv2.imread(args.image)
    if img is None:
        raise FileNotFoundError(args.image)

    bridge = CvBridge()
    rate = rospy.Rate(2)

    while not rospy.is_shutdown():
        msg = bridge.cv2_to_imgmsg(
            img, encoding="bgr8"
        )
        msg.header.stamp = rospy.Time.now()
        msg.header.frame_id = "camera"

        pub.publish(msg)
        rate.sleep()


def perception_node(args):
    """YOLO 感知与结果发布。"""
    from ultralytics import YOLO

    rospy.init_node("baseline_perception")

    bridge = CvBridge()
    model = YOLO(args.model)

    pub = rospy.Publisher(
        "/baseline/detections",
        String,
        queue_size=1
    )

    def callback(msg):
        img = bridge.imgmsg_to_cv2(
            msg, desired_encoding="bgr8"
        )

        t0 = time.perf_counter()

        result = model.predict(
            img,
            imgsz=640,
            device=args.device,
            verbose=False
        )[0]

        infer_ms = (
            time.perf_counter() - t0
        ) * 1000

        boxes = []
        for box in result.boxes:
            boxes.append({
                "cls": int(box.cls.item()),
                "conf": float(box.conf.item()),
                "xyxy": box.xyxy[0].tolist()
            })

        data = {
            "stamp": msg.header.stamp.to_sec(),
            "width": img.shape[1],
            "height": img.shape[0],
            "boxes": boxes,
            "infer_ms": infer_ms
        }

        pub.publish(String(data=json.dumps(data)))
        rospy.loginfo(
            "YOLO: %d objects, %.1f ms",
            len(boxes), infer_ms
        )

    rospy.Subscriber(
        "/baseline/image",
        Image,
        callback,
        queue_size=1,
        buff_size=2**24
    )

    rospy.spin()


def decision_node(args):
    """测试决策逻辑，不连接飞控。"""
    rospy.init_node("baseline_decision")

    pub = rospy.Publisher(
        "/baseline/action",
        String,
        queue_size=1
    )

    def callback(msg):
        data = json.loads(msg.data)
        boxes = data["boxes"]

        action = "HOLD"

        if boxes:
            target = max(
                boxes,
                key=lambda b: b["conf"]
            )

            x1, _, x2, _ = target["xyxy"]
            cx = (x1 + x2) / 2
            offset = cx / data["width"] - 0.5

            if offset < -0.1:
                action = "TARGET_LEFT"
            elif offset > 0.1:
                action = "TARGET_RIGHT"
            else:
                action = "TARGET_CENTER"

        output = {
            "stamp": data["stamp"],
            "action": action,
            "objects": len(boxes)
        }

        pub.publish(
            String(data=json.dumps(output))
        )

    rospy.Subscriber(
        "/baseline/detections",
        String,
        callback,
        queue_size=1
    )

    rospy.spin()


def monitor_node(args):
    """监测动作输出与图像信息年龄。"""
    rospy.init_node("baseline_monitor")

    def callback(msg):
        data = json.loads(msg.data)

        age_ms = (
            rospy.Time.now().to_sec()
            - data["stamp"]
        ) * 1000

        rospy.loginfo(
            "Action=%s | Objects=%d | "
            "Image age=%.1f ms",
            data["action"],
            data["objects"],
            age_ms
        )

    rospy.Subscriber(
        "/baseline/action",
        String,
        callback,
        queue_size=10
    )

    rospy.spin()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "node",
        choices=[
            "image",
            "perception",
            "decision",
            "monitor"
        ]
    )
    parser.add_argument(
        "--image", default="test.jpg"
    )
    parser.add_argument(
        "--model", default="model.pt"
    )
    parser.add_argument(
        "--device", default="0"
    )

    args = parser.parse_args(
        rospy.myargv()[1:]
    )

    nodes = {
        "image": image_node,
        "perception": perception_node,
        "decision": decision_node,
        "monitor": monitor_node
    }

    nodes[args.node](args)
