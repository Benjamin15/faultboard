cmake_minimum_required(VERSION 3.20)
project(api CXX)

set(CMAKE_CXX_STANDARD 20)
find_package(Drogon CONFIG REQUIRED)
add_executable(api main.cc)
target_link_libraries(api PRIVATE Drogon::Drogon)
