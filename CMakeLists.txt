set(srcs "lib/src/bsec2.cpp" "lib/src/commMux/commMux.cpp")

set(cpu ${IDF_TARGET})
if(cpu MATCHES "^esp32" AND NOT cpu MATCHES "^esp32s[23]$" AND NOT cpu STREQUAL "esp32")
    set(cpu "esp32c3")
endif()

# Bosch's esp32c3 build is soft-float; RISC-V targets with an FPU (ESP32-S31, ESP32-P4) use the
# single-float ABI, which ld won't mix with it. Convert a copy at build time (see hardfloat/).
if(cpu STREQUAL "esp32c3" AND CONFIG_SOC_CPU_HAS_FPU)
    set(hardfloat ON)
    list(APPEND srcs "hardfloat/bsec_float_shims.c")
endif()

idf_component_register(
  SRCS ${srcs}
  INCLUDE_DIRS "lib/src/inc" "lib/src"
  REQUIRES Bosch-BME68x-Library
)

message(STATUS "CPU variant: ${cpu}")
set(algobsec "${CMAKE_CURRENT_LIST_DIR}/lib/src/${cpu}/libalgobsec.a")
if(hardfloat)
    message(STATUS "Converting the soft-float esp32c3 libalgobsec.a for the FPU")
    idf_build_get_property(python PYTHON)
    set(script "${CMAKE_CURRENT_LIST_DIR}/hardfloat/convert_libalgobsec.py")
    set(converted "${CMAKE_CURRENT_BINARY_DIR}/libalgobsec_hardfloat.a")
    add_custom_command(
        OUTPUT "${converted}"
        COMMAND "${python}" "${script}" "${CMAKE_NM}" "${CMAKE_OBJCOPY}" "${algobsec}" "${converted}"
        DEPENDS "${algobsec}" "${script}"
        COMMENT "Converting libalgobsec.a to the single-float ABI"
        VERBATIM)
    add_custom_target(bsec2_libalgobsec_hardfloat DEPENDS "${converted}")
    add_dependencies(${COMPONENT_LIB} bsec2_libalgobsec_hardfloat)
    set(algobsec "${converted}")
    # libalgobsec.a is linked after this component's archive, so pull the shims in up front.
    target_link_libraries(${COMPONENT_LIB} INTERFACE "-u bsecsf_shims_anchor")
endif()
target_link_libraries(${COMPONENT_LIB} PRIVATE "${algobsec}")
