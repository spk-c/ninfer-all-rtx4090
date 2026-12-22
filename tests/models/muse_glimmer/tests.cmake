ninfer_add_test(ninfer_muse_frontend_test
  SOURCES "${CMAKE_CURRENT_LIST_DIR}/test_muse_frontend.cpp"
  NEEDS_SOURCE_DIR
  LIBRARIES ninfer_engine ninfer_core ninfer::json)

ninfer_add_test(ninfer_muse_kernels_test
  SOURCES "${CMAKE_CURRENT_LIST_DIR}/test_kernels.cpp"
  LIBRARIES ninfer_model_runtime)
set_tests_properties(ninfer_muse_kernels_test PROPERTIES SKIP_RETURN_CODE 77)
ninfer_op_oracle_options(ninfer_muse_kernels_test)

ninfer_add_test(ninfer_muse_vision_kernels_test
  SOURCES "${CMAKE_CURRENT_LIST_DIR}/test_vision_kernels.cpp"
  LIBRARIES ninfer_model_runtime)
set_tests_properties(ninfer_muse_vision_kernels_test PROPERTIES SKIP_RETURN_CODE 77)
ninfer_op_oracle_options(ninfer_muse_vision_kernels_test)
