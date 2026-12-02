cmake_minimum_required(VERSION 3.0.2)
project(uav01_ros)

find_package(catkin REQUIRED COMPONENTS
  rospy
  sensor_msgs
  std_msgs
  cv_bridge
)

catkin_python_setup()
catkin_package(CATKIN_DEPENDS rospy sensor_msgs std_msgs cv_bridge)
