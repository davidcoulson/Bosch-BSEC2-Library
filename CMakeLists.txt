set(cpu ${IDF_TARGET})
if(cpu MATCHES "^esp32" AND NOT cpu MATCHES "^esp32s[23]$" AND NOT cpu STREQUAL "esp32")
    set(cpu "esp32c3")
endif()

idf_component_register(
  SRCS "lib/src/bsec2.cpp" "lib/src/commMux/commMux.cpp"
  INCLUDE_DIRS "lib/src/inc" "lib/src"
  REQUIRES Bosch-BME68x-Library
)

message(STATUS "CPU variant: ${cpu}")
set(algobsec "${CMAKE_CURRENT_LIST_DIR}/lib/src/${cpu}/libalgobsec.a")

if(cpu STREQUAL "esp32c3" AND CONFIG_SOC_CPU_HAS_FPU)
    # Bosch's esp32c3 build is soft-float; RISC-V targets with an FPU (ESP32-S31, P4, H4) use the
    # single-float ABI. Link the unmodified library with the toolchain's soft-float libm and libgcc
    # into one object, so its float maths stays in software, and keep only the bsec_* API global.
    # The API passes only pointers and integers, which both ABIs pass the same way.
    set(soft_flags -march=rv32imc_zicsr_zifencei -mabi=ilp32)
    execute_process(COMMAND ${CMAKE_C_COMPILER} ${soft_flags} -print-libgcc-file-name
                    OUTPUT_VARIABLE soft_libgcc OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    execute_process(COMMAND ${CMAKE_C_COMPILER} ${soft_flags} -print-file-name=libm.a
                    OUTPUT_VARIABLE soft_libm OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    message(STATUS "Bundling the soft-float esp32c3 libalgobsec.a with ${soft_libm}")
    set(bundle "${CMAKE_CURRENT_BINARY_DIR}/libalgobsec_soft.o")
    add_custom_command(
        OUTPUT "${bundle}"
        COMMAND ${CMAKE_C_COMPILER} ${soft_flags} -nostdlib -r -o "${bundle}.tmp"
                -Wl,--whole-archive "${algobsec}" -Wl,--no-whole-archive "${soft_libm}" "${soft_libgcc}"
        COMMAND ${CMAKE_OBJCOPY} --wildcard "--keep-global-symbol=bsec_*" "${bundle}.tmp" "${bundle}"
        DEPENDS "${algobsec}"
        COMMENT "Bundling libalgobsec.a with soft-float libm and libgcc"
        VERBATIM)
    add_custom_target(bsec2_libalgobsec_soft DEPENDS "${bundle}")
    add_dependencies(${COMPONENT_LIB} bsec2_libalgobsec_soft)
    set(algobsec "${bundle}")
    # ld refuses to mix float ABIs by default; the bundle only meets the firmware at the bsec_* API.
    target_link_libraries(${COMPONENT_LIB} INTERFACE "-Wl,--no-warn-mismatch")
endif()
target_link_libraries(${COMPONENT_LIB} PRIVATE "${algobsec}")
