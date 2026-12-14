cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD pico2 CACHE STRING "W5500-EVB-Pico2 uses the Pico 2 pinout")
set(PICO_PLATFORM rp2350-arm-s CACHE STRING "")

include(pico_sdk_import.cmake)
project(step400mk2_eval_p4 C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(eval_p4
    src/main.c
    src/stck.c
    src/powerstep01.c
    src/interlock.c
    src/w5500_min.c
    src/console.c
    src/control.c
)
pico_generate_pio_header(eval_p4 ${CMAKE_CURRENT_LIST_DIR}/src/stck.pio)
target_include_directories(eval_p4 PRIVATE src)
target_compile_options(eval_p4 PRIVATE -Wall -Wextra -Wno-unused-parameter)
target_link_libraries(eval_p4
    pico_stdlib
    pico_multicore
    hardware_pio
    hardware_spi
    hardware_gpio
    hardware_watchdog
    hardware_sync
)
# UART0 (GPIO 0/1) to the Debug Probe. USB stays off so a USB host cannot stall the firmware.
pico_enable_stdio_uart(eval_p4 1)
pico_enable_stdio_usb(eval_p4 0)
pico_add_extra_outputs(eval_p4)
