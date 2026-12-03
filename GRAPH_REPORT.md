# Graph Report - AOI-capacity  (2026-12-03)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 4452 nodes · 10975 edges · 195 communities (151 shown, 44 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 509 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c786bd64`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 12
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22
- Community 23
- Community 24
- Community 25
- Community 26
- Community 27
- Community 28
- Community 29
- Community 30
- Community 31
- Community 32
- Community 33
- Community 34
- Community 35
- Community 36
- Community 37
- Community 38
- Community 39
- Community 40
- Community 41
- Community 42
- Community 43
- Community 44
- Community 45
- Community 46
- Community 47
- Community 48
- Community 49
- Community 50
- Community 51
- Community 52
- Community 53
- Community 54
- Community 55
- Community 56
- Community 57
- Community 58
- Community 59
- Community 60
- Community 61
- Community 62
- Community 63
- Community 64
- Community 65
- Community 66
- Community 67
- Community 68
- Community 69
- Community 70
- Community 71
- Community 72
- Community 73
- Community 74
- Community 75
- Community 76
- Community 77
- Community 78
- Community 79
- Community 80
- Community 81
- Community 82
- Community 83
- Community 84
- Community 85
- Community 86
- Community 87
- Community 88
- Community 89
- Community 90
- Community 91
- Community 92
- Community 93
- Community 94
- Community 95
- Community 96
- Community 97
- Community 98
- Community 99
- Community 100
- Community 101
- Community 102
- Community 103
- Community 104
- Community 105
- Community 106
- Community 107
- Community 108
- Community 109
- Community 110
- Community 111
- Community 112
- Community 113
- Community 114
- Community 115
- Community 116
- Community 117
- Community 118
- Community 119
- Community 120
- Community 121
- Community 122
- Community 123
- Community 124
- Community 125
- Community 126
- Community 127
- Community 128
- Community 129
- Community 130
- Community 131
- Community 132
- Community 133
- Community 134
- Community 135
- Community 136
- Community 137
- Community 138
- Community 139
- Community 140
- Community 141
- Community 142
- Community 143
- Community 144
- Community 145
- Community 146
- Community 147
- Community 148
- Community 149
- Community 150
- Community 151
- Community 152
- Community 153
- Community 154
- Community 155
- Community 156
- Community 157
- Community 158
- Community 159
- Community 160
- Community 161
- Community 162
- Community 163
- Community 164
- Community 167
- Community 168
- Community 169
- Community 170
- Community 171
- Community 172
- Community 173
- Community 174

## God Nodes (most connected - your core abstractions)
1. `make_cfg()` - 141 edges
2. `collect()` - 114 edges
3. `w()` - 73 edges
4. `CollectPage` - 65 edges
5. `write_html()` - 61 edges
6. `meta()` - 59 edges
7. `_collect()` - 58 edges
8. `screen()` - 54 edges
9. `rows_for_report()` - 53 edges
10. `MainWindow` - 50 edges

## Surprising Connections (you probably didn't know these)
- `fake_run()` --calls--> `_Done`  [INFERRED]
  dev/tests/test_cli_update_rerun.py → scripts/collect_wafer_logs.py
- `test_number_and_date_boxes_have_no_arrows_and_change_only_by_typing()` --uses--> `NoWheelDateEdit`  [INFERRED]
  dev/tests/test_ui_smoke.py → aoi_capacity/ui/widgets/inputs.py
- `test_update_recheck_runs_every_30_minutes_and_skips_when_busy()` --uses--> `MainWindow`  [INFERRED]
  dev/tests/test_ui_smoke.py → aoi_capacity/ui/main_window.py
- `test_full_publish_refuses_a_folder_under_an_equipment_nas()` --uses--> `NasWriteRefused`  [INFERRED]
  dev/tests/test_lot_publish.py → aoi_capacity/nas_guard.py
- `test_out_dir_under_a_nas_root_is_refused()` --uses--> `NasWriteRefused`  [INFERRED]
  dev/tests/test_lot_publish.py → aoi_capacity/nas_guard.py

## Import Cycles
- 3-file cycle: `aoi_capacity/devices.py -> aoi_capacity/kla_drives.py -> aoi_capacity/utils/paths.py -> aoi_capacity/devices.py`

## Communities (195 total, 44 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.02
Nodes (109): ALL_TABS, Animation(), B(), barsColor(), barsCtl(), barsGeom(), barsListScene(), barsMake() (+101 more)

### Community 1 - "Community 1"
Cohesion: 0.06
Nodes (89): _a(), a(), Aa(), Ae(), Ao(), _assertThisInitialized(), Ba(), be() (+81 more)

### Community 2 - "Community 2"
Cohesion: 0.05
Nodes (48): _add_report(), _cache_of(), _cli_config(), _dev_dir(), _entry_fp(), _entry_of(), _fingerprint(), _lock_replace_for() (+40 more)

### Community 3 - "Community 3"
Cohesion: 0.06
Nodes (77): applyDate(), barsHtml(), bringToFront(), calloutW(), clock(), closeTop(), cnt(), collectChip() (+69 more)

### Community 4 - "Community 4"
Cohesion: 0.05
Nodes (42): _assign_device_keys(), _collect(), advance_finished(), checkpoint(), flush_read(), log_seen(), merge(), merge_again() (+34 more)

### Community 5 - "Community 5"
Cohesion: 0.04
Nodes (40): _card(), _lot_rows(), meta(), _okw(), _rdl(), screen(), test_attention_concept_is_gone_and_old_dashboard_settings_are_ignored(), test_device_popup_follows_the_list_order_and_separates_no_record_from_idle() (+32 more)

### Community 6 - "Community 6"
Cohesion: 0.03
Nodes (37): _active(), _embedded(), _fixture_rows(), _meta(), _open_rows_page(), rdl2_page(), rdl_page(), _rdl_rows() (+29 more)

### Community 7 - "Community 7"
Cohesion: 0.06
Nodes (44): ini_roots_for(), issue_text(), _job_setup_by_table_lot(), parse_report(), rows_for_report(), split_job_setup(), _backup_ini(), _ini_at() (+36 more)

### Community 8 - "Community 8"
Cohesion: 0.05
Nodes (33): _backup_roots(), _cache_summary(), _cam_by_key(), _Counter, _drive_host(), fill_gaps_budget_into(), _fill_kla_images_into(), one() (+25 more)

### Community 9 - "Community 9"
Cohesion: 0.04
Nodes (34): _advance_cursor(), cached_days(), CacheUnreadable, _check_range(), _collect_log(), _entry_sort_stamp(), estimate_run_sec(), estimate_sec() (+26 more)

### Community 10 - "Community 10"
Cohesion: 0.05
Nodes (37): params_for_range(), blob_key(), build_meta(), items_of(), _canon(), decode(), _every(), _file_items() (+29 more)

### Community 11 - "Community 11"
Cohesion: 0.08
Nodes (7): _days_text(), _why_text(), make_button(), set_role(), _cfg(), test_out_of_scope_log_error_is_dropped_and_never_read(), test_refuses_nas_output_dir()

### Community 12 - "Community 12"
Cohesion: 0.06
Nodes (10): dur_text(), MainWindow, _UpdateSignals, _UpdateWorker, NavBar, _repolish(), ask(), error() (+2 more)

### Community 13 - "Community 13"
Cohesion: 0.05
Nodes (27): output_html(), _pump(), test_card_remembers_days_runs_and_blocks_collect(), _pump(), test_closing_during_manual_publish_asks_and_waits_for_it(), test_collect_flow_writes_html_and_updates_status(), test_collect_range_is_editable_and_saved(), test_collect_refuses_out_of_scope_devices() (+19 more)

### Community 15 - "Community 15"
Cohesion: 0.06
Nodes (31): category(), family(), lotcore(), q(), ac(), bt(), flatten(), full() (+23 more)

### Community 16 - "Community 16"
Cohesion: 0.07
Nodes (52): addDays(), buildModel(), buildModelLegacy(), buildModelV3(), causeOf(), causeText(), cmpDev(), devPath() (+44 more)

### Community 17 - "Community 17"
Cohesion: 0.06
Nodes (7): _c(), DeviceStrip, _left_text(), LoadingOverlay, ProgressStrip, _PulseDot, _state_label()

### Community 18 - "Community 18"
Cohesion: 0.07
Nodes (31): collect(), test_corrupt_and_missing_cache_are_always_saved(), test_on_device_callback_reports_states(), test_collect_with_bad_scope_raises_before_any_nas_call_and_writes_nothing(), test_collector_reads_params_once_per_report_and_html_carries_them(), test_fill_params_reads_only_wafer_folders_of_reports_without_snapshots(), test_fill_params_skips_a_wafer_folder_rewritten_by_a_later_scan(), test_fill_params_stop_keeps_what_was_read_and_resumes() (+23 more)

### Community 19 - "Community 19"
Cohesion: 0.08
Nodes (23): wait_orphan_threads(), setup_logging(), default_devices_csv(), devices_csv_path(), _ensure_dir(), ensure_user_files(), install_root(), log_file() (+15 more)

### Community 20 - "Community 20"
Cohesion: 0.07
Nodes (20): em(), pt(), q(), q(), core(), q(), build(), load() (+12 more)

### Community 21 - "Community 21"
Cohesion: 0.08
Nodes (23): check_target(), device_links(), _devices_csv(), fake_payload(), file_url(), guide_page(), hammer(), hold_test() (+15 more)

### Community 22 - "Community 22"
Cohesion: 0.06
Nodes (32): _batch_from_rows(), cause_field(), failed_batch_row(), _first(), _is_error_row(), _is_placeholder(), is_unmapped_status(), job_folder_variants() (+24 more)

### Community 23 - "Community 23"
Cohesion: 0.07
Nodes (27): _age_text(), collect_kla(), merge(), p1(), p2(), p3(), p3p(), _fmt() (+19 more)

### Community 24 - "Community 24"
Cohesion: 0.07
Nodes (49): avg(), crCell(), crSummary(), crTip(), exFam(), f0(), f1(), famIndex() (+41 more)

### Community 25 - "Community 25"
Cohesion: 0.08
Nodes (26): check_or_raise(), ConfigError, fatal(), is_single_name(), normalize_config(), parse_bool(), parse_int(), Problem (+18 more)

### Community 26 - "Community 26"
Cohesion: 0.07
Nodes (26): cache_failures(), clamp_days(), _dev_name(), device_facts(), fetch_content(), file_path_of(), gather(), is_failure_record() (+18 more)

### Community 27 - "Community 27"
Cohesion: 0.08
Nodes (28): cache_file(), data_root(), output_dir(), prefs_file(), load(), migrate(), _norm_dir(), patch() (+20 more)

### Community 28 - "Community 28"
Cohesion: 0.08
Nodes (25): _att(), _lot_keys(), _lot_pick(), _lot_screen(), test_lot_list_label_is_kla_name_with_camtek_code_and_search_stays_inside_words(), test_lot_tab_cards_count_distinct_wafers_and_skip_test_errors(), test_lot_tab_counts_rows_it_cannot_group_and_duplicate_ids(), test_lot_tab_groups_by_wafer_id_not_by_name_and_follows_devices() (+17 more)

### Community 29 - "Community 29"
Cohesion: 0.08
Nodes (28): publish_full(), publish_lot(), embedded(), _cfg(), _fake_runs(), _publish_cfg(), test_data_file_replace_retries_a_brief_lock_and_stale_tmp_goes_first(), test_full_and_lot_publish_do_not_touch_each_others_data() (+20 more)

### Community 30 - "Community 30"
Cohesion: 0.06
Nodes (27): _assets_snapshot(), _fingerprint(), _load(), _on(), _package_assets_untouched(), test_build_paths_leave_the_package_folder_untouched(), test_default_temp_js_sits_next_to_the_template(), test_dev_requirements_declare_yaml_and_playwright_but_runtime_does_not() (+19 more)

### Community 31 - "Community 31"
Cohesion: 0.08
Nodes (30): _ci_gate(), _is_full_sha(), _extract(), _fail_move_when(), _loose_app(), _run(), _runs(), _serve_runs() (+22 more)

### Community 32 - "Community 32"
Cohesion: 0.09
Nodes (43): behindAt(), calloutFit(), canAnim(), countUp(), deckSnap(), enterAnim(), enterView(), Flip() (+35 more)

### Community 33 - "Community 33"
Cohesion: 0.09
Nodes (28): load_config(), main(), _print(), _progress_printer(), cb(), rerun_args(), rerun_without_update(), _bat() (+20 more)

### Community 34 - "Community 34"
Cohesion: 0.09
Nodes (16): CollectorSignals, CollectorWorker, CollectResult, _publish_why(), _collect_signals(), test_csv_lock_completes_with_warnings_not_failed(), locked(), test_failure_is_reported_not_raised() (+8 more)

### Community 35 - "Community 35"
Cohesion: 0.14
Nodes (30): at(), busy(), run(), test_a_wafer_crossing_midnight_is_split_between_the_two_days_and_counted_once(), test_an_untimed_error_takes_the_uncovered_minutes_of_its_batch_window(), test_collection_day_denominator_is_the_last_record_of_all_devices(), test_day_falls_back_to_the_last_data_day_when_the_collection_day_has_no_data(), test_default_profile_is_product_with_the_four_rules_on_and_constants_match() (+22 more)

### Community 36 - "Community 36"
Cohesion: 0.10
Nodes (6): P(), card2(), card(), fmt(), ok(), pick()

### Community 37 - "Community 37"
Cohesion: 0.09
Nodes (23): _check_zip_entries(), _default_branch(), _describe_err(), _http_get(), _is_ssl_verify_error(), latest_commit(), _latest_self_healing(), _latest_via_api() (+15 more)

### Community 38 - "Community 38"
Cohesion: 0.09
Nodes (22): backup_cutoff(), _pool_size(), scan_dirs_of(), with_dirs(), make_device(), _case_insensitive_isdir(), _cfg(), _many_devices() (+14 more)

### Community 39 - "Community 39"
Cohesion: 0.11
Nodes (22): plan_run(), as_old_cache(), test_plan_run_never_rederives_rows_and_memoizes_by_file_stamp(), test_plan_run_reports_first_then_incremental(), _cache(), _sec_rows(), test_fill_gaps_fills_scan_ratio_from_wafer_folder_only_and_marks_reports(), test_fill_gaps_leaves_value_empty_when_folder_was_rewritten_later() (+14 more)

### Community 40 - "Community 40"
Cohesion: 0.09
Nodes (17): assert_local(), _drop_stale_tmp(), _ensure_lnk(), Kind, latest_text(), lnk_target(), make_lnk(), _pointed_name() (+9 more)

### Community 41 - "Community 41"
Cohesion: 0.10
Nodes (33): afterPaint(), bootPhase(), errorPanel(), gunzip64(), init(), layoutPairLabels(), loadDemo(), log() (+25 more)

### Community 42 - "Community 42"
Cohesion: 0.09
Nodes (8): _card(), _date_edit(), _GapRow, _label(), ModeCard, _repolish(), _row(), _tool()

### Community 43 - "Community 43"
Cohesion: 0.11
Nodes (23): unfold(), _cache_of(), _count_htm_reads(), spy(), _csv(), _fingerprint(), _raw(), _row() (+15 more)

### Community 44 - "Community 44"
Cohesion: 0.07
Nodes (18): cache_status(), one(), parse_recipe_settings(), _read_cache_text(), read_ini(), read_recipe_settings(), _validate_cache_file(), decode_text() (+10 more)

### Community 45 - "Community 45"
Cohesion: 0.07
Nodes (12): test_boot_screen_runs_before_the_data_and_moves_on_the_compositor_only(), test_browser_never_reads_the_nas_itself(), test_light_only_theme(), test_links_to_new_tabs_have_no_opener(), test_no_network_use_at_all(), test_removed_features_stay_removed(), test_screen_terms_are_the_design_terms_and_old_ones_are_gone(), test_status_classification_matches_the_python_side_and_the_design_script() (+4 more)

### Community 46 - "Community 46"
Cohesion: 0.11
Nodes (19): _cfg(), _cursor_of(), _embedded(), test_auto_row_finds_allowed_machines_without_listing_the_share(), test_auto_row_pointing_at_an_out_of_scope_machine_itself_is_blocked(), test_check_rows_reports_out_of_scope_without_touching(), test_cli_run_stays_in_scope(), test_collect_entry_points_stay_in_scope() (+11 more)

### Community 47 - "Community 47"
Cohesion: 0.08
Nodes (30): concurrency, cancel-in-progress, group, SHA, permissions, runs-on, steps, jobs (+22 more)

### Community 48 - "Community 48"
Cohesion: 0.15
Nodes (18): collect_one(), copy_ini_for(), copy_report(), diagnose(), find_subdir(), list_folder(), lot_marks(), main() (+10 more)

### Community 49 - "Community 49"
Cohesion: 0.10
Nodes (15): _candidates(), device_id(), dir_key(), _dirs_of(), display_name(), _entry(), find_subdir(), _has_report() (+7 more)

### Community 50 - "Community 50"
Cohesion: 0.12
Nodes (17): probe(), kla_name(), missed_in_scope(), _probe_auto(), allowed_keys(), allows_row(), describe(), is_allowed() (+9 more)

### Community 51 - "Community 51"
Cohesion: 0.10
Nodes (10): install_excepthook(), hook(), host_for(), _native(), notice(), _scrim_color(), SheetHost, _toggle() (+2 more)

### Community 52 - "Community 52"
Cohesion: 0.14
Nodes (17): copy_app_tree(), _copytree(), _default_branch_name(), _fetch_runtime(), _git_head(), _q(), _import_app_module(), _isolated() (+9 more)

### Community 53 - "Community 53"
Cohesion: 0.11
Nodes (15): default_root(), file_digest(), _jobs(), _lot_open_lines(), _lot_open_result(), _make_dir(), _move(), _one() (+7 more)

### Community 54 - "Community 54"
Cohesion: 0.22
Nodes (25): deps_blocked(), download_and_apply(), last_error(), _app(), _branch_zip(), _exe_install(), _fake_pip(), _serve() (+17 more)

### Community 55 - "Community 55"
Cohesion: 0.08
Nodes (11): _fingerprint(), _report(), test_a_report_without_a_lot_never_lists_the_setup_folder(), test_device_roots_are_listed_near_the_top_of_the_file(), test_diagnose_points_at_an_unexpected_report_folder_name(), test_loadport_placeholder_is_not_taken_as_the_lot(), test_lot_suffix_split(), test_norm_root_fixes_bare_drive_letter() (+3 more)

### Community 56 - "Community 56"
Cohesion: 0.14
Nodes (16): deps_installed(), deps_marker(), ensure_deps(), pip_install_cmd(), req_fingerprint(), req_lines(), write_deps_marker(), _root() (+8 more)

### Community 57 - "Community 57"
Cohesion: 0.13
Nodes (15): list_top(), lot_table(), main(), parse_result(), parse_ts(), pick_copies(), pick_lots(), read_head() (+7 more)

### Community 58 - "Community 58"
Cohesion: 0.11
Nodes (18): make_cfg(), test_cancel_before_any_read_leaves_cache_and_output_untouched(), stop(), test_cancel_still_works_while_reading_in_parallel(), test_csv_on_nas_is_refused_not_downgraded_to_a_warning(), test_collect_fixes_performance_values_instead_of_failing(), kla_nas(), klarf() (+10 more)

### Community 59 - "Community 59"
Cohesion: 0.12
Nodes (14): _make_nas(), _report(), _snapshot(), test_all_never_exceeds_ten_zip_parts(), test_all_reads_every_lot_in_window_bundles_results_and_dedups_params_across_lots(), test_all_tops_up_sparse_jobs_from_older_lots(), put(), test_collects_read_only_dedups_and_splits() (+6 more)

### Community 60 - "Community 60"
Cohesion: 0.12
Nodes (15): _decrypt(), import_zips(), man(), read(), _open_zips(), _wanted(), agg(), card() (+7 more)

### Community 61 - "Community 61"
Cohesion: 0.10
Nodes (14): _batch(), _clean_batches(), _hhmm(), test_report_popup_marks_slow_batches_by_time_per_wafer_not_by_batch_length(), test_report_tab_counts_a_batch_that_crosses_midnight_once(), test_report_tab_defect_is_the_per_wafer_median_with_the_mean_in_small_text(), test_report_tab_first_card_is_the_device_median_like_the_bars(), test_report_tab_judges_time_per_wafer_within_each_device_not_across_the_fleet() (+6 more)

### Community 62 - "Community 62"
Cohesion: 0.17
Nodes (19): build_exe(), clean_stale_output(), _default_run(), _dir_size_mb(), _ensure_venv(), exe_out_dirname(), import_probe_cmd(), _load_portable_impl() (+11 more)

### Community 63 - "Community 63"
Cohesion: 0.11
Nodes (17): _cache_device(), _carry_over(), newest_of(), _entry_newest(), apply(), one(), one(), parse_dt() (+9 more)

### Community 64 - "Community 64"
Cohesion: 0.12
Nodes (13): _no_input(), test_console_path_waits_for_enter(), test_ensure_deps_failure_notifies_with_log_path_and_returns_false(), test_input_failures_fall_back_without_raising(), test_notice_path_never_imports_pyqt6(), test_stdin_none_skips_input_and_prints_when_no_messagebox(), test_windows_uses_messagebox_when_stdin_is_none(), test_windows_without_windll_or_a_failing_box_prints_instead() (+5 more)

### Community 65 - "Community 65"
Cohesion: 0.09
Nodes (14): fake_nas(), _no_startup_side_effects(), qapp(), _qt_app(), _no_real_subprocess(), fake_win(), scoped_nas(), fixture() (+6 more)

### Community 66 - "Community 66"
Cohesion: 0.09
Nodes (14): _check(), read_again(), read_one(), read_raw(), CollectCancelled, _decode_report(), RebuildRejected, _run() (+6 more)

### Community 67 - "Community 67"
Cohesion: 0.16
Nodes (13): _attach_dirs(), _dedupe_sort(), devices_from_csv(), devices_from_rows(), discover_devices(), _discover_under(), _found(), _log() (+5 more)

### Community 68 - "Community 68"
Cohesion: 0.08
Nodes (5): _DaysWorker, _GapFillWorker, _HtmlOnlyWorker, _PlanWorker, _PublishWorker

### Community 69 - "Community 69"
Cohesion: 0.10
Nodes (8): eta(), eta_text(), Collapsible, ensure_html(), exists(), html_path(), last_collect_time(), test_ensure_html_creates_openable_file_without_collecting()

### Community 70 - "Community 70"
Cohesion: 0.14
Nodes (13): apply_to_app(), colors(), is_dark_mode(), normalize_color_mode(), palettes(), parse_template_tokens(), render_qss(), set_color_mode() (+5 more)

### Community 71 - "Community 71"
Cohesion: 0.09
Nodes (14): ctx, fs, html, input, js, path, stub(), vm (+6 more)

### Community 72 - "Community 72"
Cohesion: 0.20
Nodes (15): _bundle(), _layout(), _marker(), _mk(), test_first_run_uses_the_console_python(), test_later_runs_are_windowless(), test_missing_console_python_falls_back_to_pythonw(), test_swap_applies_pending_update() (+7 more)

### Community 73 - "Community 73"
Cohesion: 0.16
Nodes (11): load(), read_bytes(), sample_path(), sha256(), sample(), sample(), sample(), _fixture_phrases() (+3 more)

### Community 74 - "Community 74"
Cohesion: 0.13
Nodes (9): test_extract_script_runs_on_the_product_sample(), build(), embedded_text(), build(), bundle_template(), encode_camel_attrs(), main(), offline_variant() (+1 more)

### Community 75 - "Community 75"
Cohesion: 0.12
Nodes (12): bootCore(), loop(), S, bootScene(), assign(), build(), lotFrame(), waferLayout() (+4 more)

### Community 77 - "Community 77"
Cohesion: 0.14
Nodes (4): SettingsPage, hrow(), pub_row(), NoWheelSpinBox

### Community 78 - "Community 78"
Cohesion: 0.12
Nodes (9): _fake_out(), _load(), test_run_build_lite_with_fakes(), test_verify_checks_pass_on_valid_lite_output(), test_verify_full_requires_packages_and_marker(), test_verify_lite_rejects_marker_and_internal(), test_verify_rejects_big_launcher_and_missing_template_placeholder(), test_version_stamp_json() (+1 more)

### Community 79 - "Community 79"
Cohesion: 0.19
Nodes (14): _add(), _cache(), _fake_lister(), _name_for(), _reports(), test_backfill_and_recover_always_list_everything(), test_full_listing_interval_defaults_to_seven_days_and_is_configurable(), age_full_listing() (+6 more)

### Community 80 - "Community 80"
Cohesion: 0.12
Nodes (12): categories(), find_subdir(), is_placeholder(), name_day(), norm_root(), read_bytes(), scan_dirs(), survey_device() (+4 more)

### Community 81 - "Community 81"
Cohesion: 0.10
Nodes (6): _IniMemo, read_recipes_info(), test_ini_memo_classifies_missing_the_same(), test_read_recipes_info_keeps_recipe_order(), _report_tree(), test_single_scan_report_opens_recipes_info_once_not_per_wafer()

### Community 82 - "Community 82"
Cohesion: 0.14
Nodes (11): password_files(), read_credentials(), reconnect(), _remote_of(), _win_connect(), test_no_password_file_means_no_attempt(), test_not_windows_or_not_drive_letter_does_nothing(), test_out_of_scope_kla_row_never_reconnects() (+3 more)

### Community 83 - "Community 83"
Cohesion: 0.13
Nodes (15): scandir(), file_times(), _ft(), _list_files(), ms_since(), op_find_exact(), op_getattr(), op_isdir() (+7 more)

### Community 84 - "Community 84"
Cohesion: 0.16
Nodes (10): candidates(), download_dirs(), load(), normalize(), _read(), _shell_downloads(), test_load_picks_the_latest_saved_among_data_folder_and_downloads(), test_normalize_drops_bad_and_duplicate_entries() (+2 more)

### Community 85 - "Community 85"
Cohesion: 0.14
Nodes (11): _launch(), page_factory(), test_tab_indicator_moves_like_a_body_dragged_by_its_front(), test_gather_and_write_report(), resolver(), _dns(), _snapshot(), test_other_share_on_same_server_is_allowed_but_noted() (+3 more)

### Community 86 - "Community 86"
Cohesion: 0.15
Nodes (11): _ansi(), _enabled(), _lnk_current(), _lnk_has(), _lnk_points_to(), publish_after_collect(), _run_one(), _same_folder() (+3 more)

### Community 87 - "Community 87"
Cohesion: 0.17
Nodes (9): _default_run(), git_sha(), main(), measure(), model_version(), changed_files(), check(), is_code() (+1 more)

### Community 88 - "Community 88"
Cohesion: 0.22
Nodes (13): _cfg(), _files(), _make_cache(), _meta_of(), test_one_button_opens_both_files_in_turn_and_collects_the_results(), browser(), test_one_button_stop_while_waiting(), test_one_button_without_a_download_asks_for_the_band_numbers() (+5 more)

### Community 89 - "Community 89"
Cohesion: 0.18
Nodes (12): _full(), local(), _make_zip(), _patch_download(), test_git_update_reports_already_up_to_date(), test_git_update_stops_when_working_tree_is_dirty(), fake_git(), test_main_uses_zip_when_folder_is_not_a_git_checkout() (+4 more)

### Community 90 - "Community 90"
Cohesion: 0.12
Nodes (10): _list_all(), one(), _needs_recovery(), _rel_key(), _rel_under_device(), report_key(), report_name_patterns(), _strip_long_prefix() (+2 more)

### Community 91 - "Community 91"
Cohesion: 0.16
Nodes (9): _stage_tree(), _verify_staged(), _write_version(), _write_version_to(), _fake_repo(), test_github_archive_contains_only_deploy_files(), test_staging_real_tree_passes_verification_and_top_level_equals_allow_list(), test_staging_top_level_equals_allow_list_even_with_junk_in_source_root() (+1 more)

### Community 92 - "Community 92"
Cohesion: 0.12
Nodes (9): is_under(), test_device_index_exact_hits_and_legacy_path_fallback_agree_with_linear_search(), linear(), _count_report_reads(), spy(), nas(), spy(), test_dynamic_no_write_under_nas() (+1 more)

### Community 93 - "Community 93"
Cohesion: 0.15
Nodes (9): _out_of_scope_meta(), ensure_camtek_rows(), ensure_kla_rows(), read_devices_csv(), write_devices_csv(), test_read_csv_cp949_and_utf8_and_aliases(), test_read_csv_without_header_and_comments(), test_write_then_read_roundtrip() (+1 more)

### Community 94 - "Community 94"
Cohesion: 0.17
Nodes (10): _range_pick(), rows_for_range(), _wafer_key(), _cfg(), _embedded(), _model(), test_a_chosen_period_draws_only_its_days_and_matches_the_whole_file(), test_default_html_is_the_last_html_days_of_the_data_in_one_file() (+2 more)

### Community 95 - "Community 95"
Cohesion: 0.18
Nodes (10): _bundled_python(), _discard(), _ensure_deps(), _file_text(), _move(), _promote_in_place(), _remove(), _requirements_differ() (+2 more)

### Community 96 - "Community 96"
Cohesion: 0.13
Nodes (9): _count_nas_reads(), count(), spy(), spy_bytes(), test_cli_help_describes_what_backfill_really_does(), test_parser_version_bump_reclassifies_cached_rows_without_touching_the_nas(), test_recover_rereads_only_reports_whose_ini_was_missing(), test_refresh_window_via_cfg_key_matches_the_argument() (+1 more)

### Community 97 - "Community 97"
Cohesion: 0.19
Nodes (9): f0(), f1(), grade(), img(), mainok(), mrow(), rec(), t2card() (+1 more)

### Community 98 - "Community 98"
Cohesion: 0.26
Nodes (9): download(), git(), git_update(), is_git_repo(), main(), _opener(), repo_root(), say() (+1 more)

### Community 99 - "Community 99"
Cohesion: 0.16
Nodes (10): HtmlPrep, write_html(), test_write_html_failure_keeps_the_previous_html(), test_write_html_rejects_template_without_exactly_one_data_slot(), test_csv_programming_error_is_not_swallowed(), test_write_html_embeds_data_and_mode(), test_write_html_embeds_timing_and_counts(), _cfg() (+2 more)

### Community 100 - "Community 100"
Cohesion: 0.15
Nodes (12): check_for_update(), deps_changed(), _gate_info(), _install_root(), manual_check(), _pending_dir(), update_pending(), test_check_and_manual_hold_when_ci_not_passed() (+4 more)

### Community 102 - "Community 102"
Cohesion: 0.17
Nodes (10): _app_root(), current_version(), ensure_version_file(), _git_head(), _git_head_ref(), _identity(), is_git_checkout(), _version_file() (+2 more)

### Community 103 - "Community 103"
Cohesion: 0.16
Nodes (8): _cache(), _picked(), test_bulk_listing_failure_falls_back_to_scandir(), test_file_growing_while_read_is_not_truncated(), test_full_listing_uses_the_bulk_lister_and_picks_the_same_reports(), test_os_open_in_nas_guard_is_read_only(), test_small_file_is_read_with_one_read_call(), spy()

### Community 104 - "Community 104"
Cohesion: 0.22
Nodes (7): collect_lot(), is_bundle(), pack_lot_all(), Packer, recipe_mode(), safe(), stamp()

### Community 105 - "Community 105"
Cohesion: 0.14
Nodes (8): _gzip64(), _build_html(), _open_quiet(), page(), test_boot_screen_covers_four_seconds_then_reveals_the_real_screen(), test_brand_mark_has_no_tile_and_replays_every_10_seconds(), test_compressed_data_that_cannot_be_opened_shows_the_error_panel(), test_compressed_publish_data_opens_and_save_copy_stays_compressed()

### Community 106 - "Community 106"
Cohesion: 0.20
Nodes (9): _call_name(), _enclosing_function(), _snapshot(), test_assert_local_and_check_cfg(), test_nas_guard_module_has_no_write_helpers(), test_publish_module_writes_only_in_guarded_functions(), test_static_every_write_function_guards_first(), test_static_write_calls_only_in_allowed_functions() (+1 more)

### Community 107 - "Community 107"
Cohesion: 0.19
Nodes (7): _fingerprint(), _load(), test_build_produces_one_closed_file_whose_logic_parses(), test_build_writes_only_where_it_is_told(), test_camel_attrs_are_encoded_only_in_markup_not_in_the_script(), test_offline_variant_waits_for_window_data_instead_of_fetching(), _tracked_design_files_untouched()

### Community 108 - "Community 108"
Cohesion: 0.23
Nodes (6): _FakeBuild, _out(), _polluted(), test_no_zip_when_verification_fails(), test_polluted_dist_ships_no_cache_log_or_backup_but_keeps_runtime(), test_zip_layout_and_instructions()

### Community 109 - "Community 109"
Cohesion: 0.20
Nodes (9): _embed_rows(), g(), test_embedded_rows_are_folded_into_a_string_pool(), _open(), _rows(), test_self_test_band_reports_open_time_and_no_errors(), test_self_test_downloads_one_result_file_with_the_token(), test_without_a_token_the_self_test_downloads_nothing() (+1 more)

### Community 110 - "Community 110"
Cohesion: 0.19
Nodes (8): app_icon(), raw_stub_url(), shortcut_bytes(), shortcut_text(), stub_url(), write_shortcut(), test_publish_removes_our_old_share_icon_only(), test_shortcut_points_at_the_stub_with_an_encoded_file_url()

### Community 111 - "Community 111"
Cohesion: 0.19
Nodes (6): isolated_data(), pytest_collection_modifyitems(), set_home(), shard_pick(), _It, test_shards_partition_all_tests_exactly()

### Community 112 - "Community 112"
Cohesion: 0.22
Nodes (8): decode(), decrypt_bytes(), _enc_secret(), encrypt_bytes(), _keystream(), main(), parse_args(), say()

### Community 113 - "Community 113"
Cohesion: 0.24
Nodes (7): _ask(), _ask_int(), _ask_levels(), _ask_yes(), interactive(), main(), _pause()

### Community 114 - "Community 114"
Cohesion: 0.22
Nodes (6): app_paths(), _error(), launch_cmd(), Layout, main(), swap_pending()

### Community 115 - "Community 115"
Cohesion: 0.19
Nodes (12): now_s(), op_isfile(), op_open_read(), progress(), resolve_wafer(), _run_level(), one(), stage_methods() (+4 more)

### Community 116 - "Community 116"
Cohesion: 0.19
Nodes (7): wait_download(), _Clock, _result(), stop(), test_wait_download_finds_the_tokened_file_and_skips_others(), sleep(), test_wait_download_times_out_and_stops()

### Community 117 - "Community 117"
Cohesion: 0.19
Nodes (6): content_sha(), entries(), test_every_archived_file_matches_its_original_fingerprint(), test_everything_under_archive_is_listed(), test_manifest_has_entries_and_no_duplicates(), test_no_compiled_python_is_tracked()

### Community 118 - "Community 118"
Cohesion: 0.26
Nodes (10): engineCore(), loop(), S, engineScene(), assign(), build(), makeLib(), curl() (+2 more)

### Community 119 - "Community 119"
Cohesion: 0.30
Nodes (8): collect_files(), instructions_text(), _load_build_module(), main(), make_zip(), read_version(), should_include(), zip_basename()

### Community 120 - "Community 120"
Cohesion: 0.27
Nodes (9): pick(), run(), collect_one(), done_ok(), limit_reached(), run_all(), run_wide(), take() (+1 more)

### Community 122 - "Community 122"
Cohesion: 0.26
Nodes (10): allocate(), log(), real_collect_summary(), _run(), run_cmd(), _run_real(), step(), stage_devices() (+2 more)

### Community 123 - "Community 123"
Cohesion: 0.23
Nodes (3): Deadline, OpRecorder, real_collect_runs()

### Community 124 - "Community 124"
Cohesion: 0.20
Nodes (8): _load_resume(), read_cache_file(), test_cache_rows_are_folded_on_disk_and_come_back_exactly(), test_first_run_reads_everything_and_second_run_reads_nothing(), _cache_rows(), test_cache_keeps_codes_only_and_outputs_carry_the_sentence(), test_old_free_text_rows_and_new_coded_rows_coexist_and_wording_changes_need_no_recollection(), test_other_device_cache_is_kept_but_excluded_from_output()

### Community 125 - "Community 125"
Cohesion: 0.18
Nodes (5): check_rows(), probe(), _is_kla_root(), _CheckWorker, test_check_rows_status()

### Community 126 - "Community 126"
Cohesion: 0.33
Nodes (11): navBox(), navCancel(), navGo(), navInd(), navNow(), navParts(), navRest(), navSet() (+3 more)

### Community 127 - "Community 127"
Cohesion: 0.25
Nodes (5): _git(), _load(), test_check_requires_the_doc_only_when_code_changed(), test_code_paths_match_the_opt_in_hook(), test_main_looks_at_the_merge_base_range_not_only_the_last_commit()

### Community 128 - "Community 128"
Cohesion: 0.29
Nodes (5): main(), measure(), old_write_html(), rss_mb(), timed()

### Community 129 - "Community 129"
Cohesion: 0.18
Nodes (10): env, PIP_DISABLE_PIP_VERSION_CHECK, jobs, progress-doc, name, permissions, contents, if (+2 more)

### Community 130 - "Community 130"
Cohesion: 0.29
Nodes (11): steps, steps, AOI_SHARD, QT_QPA_PLATFORM, steps, env, id, name (+3 more)

### Community 131 - "Community 131"
Cohesion: 0.22
Nodes (9): analyze(), _diff(), dist(), _dt_of(), med_ci(), parse_ini_bytes(), pct(), stage_times() (+1 more)

### Community 132 - "Community 132"
Cohesion: 0.24
Nodes (5): _emb_json(), _payload(), _payload_join(), _old_embed(), test_embed_and_payload_match_the_old_copy_then_fold_then_dump()

### Community 133 - "Community 133"
Cohesion: 0.20
Nodes (6): globals_(), run_raw(), test_kla_tb500_job_names_are_shortened_for_display_only(), test_recipe_lot_unit_verdict_shows_per_day_throughput_and_hour_labels(), test_unfold_rejects_out_of_range_pool_index_and_duplicate_columns(), ts()

### Community 134 - "Community 134"
Cohesion: 0.33
Nodes (5): build(), graphify_cmds(), inline_scripts(), main(), write_inline_js()

### Community 135 - "Community 135"
Cohesion: 0.22
Nodes (5): expand_roots(), normalize(), _share_root(), _unc_for_drive(), test_expand_roots_adds_share_root_for_unc()

### Community 136 - "Community 136"
Cohesion: 0.22
Nodes (5): NasWriteRefused, error_kind(), run_one(), test_publish_error_kind_names_the_reason(), __init__()

### Community 137 - "Community 137"
Cohesion: 0.22
Nodes (3): check(), Stopped, PerfTestWorker

### Community 138 - "Community 138"
Cohesion: 0.22
Nodes (5): _open_recipe(), test_recipe_close_point_labels_do_not_overlap(), test_recipe_device_row_opens_popup_with_keyboard_and_row_stays_same_node(), test_recipe_how_summary_and_details_are_accessible(), test_recipe_no_match_clearly_identifies_retained_or_empty_detail()

### Community 139 - "Community 139"
Cohesion: 0.28
Nodes (3): tripwire(), wrap(), Tripwire

### Community 140 - "Community 140"
Cohesion: 0.25
Nodes (9): name, runs-on, strategy, timeout-minutes, strategy, browser, shard, fail-fast (+1 more)

### Community 142 - "Community 142"
Cohesion: 0.25
Nodes (3): find_pattern(), FoundEntry, _Stat

### Community 143 - "Community 143"
Cohesion: 0.39
Nodes (7): BAR_G, BARS_IDLE, barsColor(), barsCtl(), barsGeom(), barsListScene(), barsMake()

### Community 144 - "Community 144"
Cohesion: 0.25
Nodes (8): with, cache, cache-dependency-path, fetch-depth, key, node-version, path, python-version

### Community 147 - "Community 147"
Cohesion: 0.38
Nodes (5): bt(), flatten(), full(), num(), same()

### Community 148 - "Community 148"
Cohesion: 0.29
Nodes (3): LABELS, PW, TH

### Community 149 - "Community 149"
Cohesion: 0.29
Nodes (4): job_folder_variants(), lot_dir_of(), read_lot_all(), submit()

### Community 150 - "Community 150"
Cohesion: 0.33
Nodes (4): Ca(), Vb(), wb(), Xb()

### Community 151 - "Community 151"
Cohesion: 0.33
Nodes (3): fake_run(), _Done, _Full

### Community 153 - "Community 153"
Cohesion: 0.33
Nodes (3): run_all.sh script, run_set.sh script, run_text.sh script

### Community 155 - "Community 155"
Cohesion: 0.40
Nodes (3): test_ini_memo_lets_concurrent_readers_share_one_open(), slow(), test_run_stops_fast_without_waiting_for_slow_reads()

### Community 159 - "Community 159"
Cohesion: 0.40
Nodes (3): run_grouped(), stage_reports(), Wafer

### Community 161 - "Community 161"
Cohesion: 0.50
Nodes (4): name, runs-on, timeout-minutes, core

### Community 162 - "Community 162"
Cohesion: 0.50
Nodes (4): on, pull_request, push, branches

### Community 164 - "Community 164"
Cohesion: 0.67
Nodes (3): concurrency, cancel-in-progress, group

## Knowledge Gaps
- **44 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `CollectPage` connect `Community 14` to `Community 68`, `Community 69`, `Community 42`, `Community 11`, `Community 12`, `Community 13`, `Community 77`, `Community 27`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Are the 43 inferred relationships involving `collect()` (e.g. with `run()` and `test_zero_new_rows_but_state_change_still_saves()`) actually correct?**
  _`collect()` has 43 INFERRED edges - model-reasoned connections that need verification._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.016658500734933857 - nodes in this community are weakly interconnected._
- **Why does `make_cfg()` connect `Community 58` to `Community 2`, `Community 11`, `Community 13`, `Community 18`, `Community 19`, `Community 25`, `Community 28`, `Community 34`, `Community 38`, `Community 39`, `Community 43`, `Community 46`, `Community 67`, `Community 79`, `Community 82`, `Community 92`, `Community 96`, `Community 99`, `Community 103`, `Community 106`, `Community 111`, `Community 124`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.06367041198501873 - nodes in this community are weakly interconnected._
- **Why does `_collect()` connect `Community 4` to `Community 66`, `Community 67`, `Community 8`, `Community 9`, `Community 44`, `Community 81`, `Community 18`, `Community 50`, `Community 23`, `Community 25`, `Community 124`, `Community 93`, `Community 63`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Should `Community 2` be split into smaller, more focused modules?**
  _Cohesion score 0.04715189873417722 - nodes in this community are weakly interconnected._