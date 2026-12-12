# Graph Report - AOI-capacity  (2026-12-12)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 4478 nodes · 11026 edges · 208 communities (160 shown, 48 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 492 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `31698f71`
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
- Community 165
- Community 166
- Community 167
- Community 168
- Community 169
- Community 170
- Community 171
- Community 172
- Community 175
- Community 176
- Community 177
- Community 178
- Community 179
- Community 180
- Community 181
- Community 182
- Community 183
- Community 184
- Community 185
- Community 186
- Community 187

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
- `test_number_and_date_boxes_have_no_arrows_and_change_only_by_typing()` --uses--> `NoWheelDateEdit`  [INFERRED]
  dev/tests/test_ui_smoke.py → aoi_capacity/ui/widgets/inputs.py
- `test_update_recheck_runs_every_30_minutes_and_skips_when_busy()` --uses--> `MainWindow`  [INFERRED]
  dev/tests/test_ui_smoke.py → aoi_capacity/ui/main_window.py
- `test_full_publish_refuses_a_folder_under_an_equipment_nas()` --uses--> `NasWriteRefused`  [INFERRED]
  dev/tests/test_lot_publish.py → aoi_capacity/nas_guard.py
- `test_out_dir_under_a_nas_root_is_refused()` --uses--> `NasWriteRefused`  [INFERRED]
  dev/tests/test_lot_publish.py → aoi_capacity/nas_guard.py
- `test_publish_refuses_a_folder_under_an_equipment_nas()` --uses--> `NasWriteRefused`  [INFERRED]
  dev/tests/test_lot_publish.py → aoi_capacity/nas_guard.py

## Import Cycles
- 3-file cycle: `aoi_capacity/devices.py -> aoi_capacity/kla_drives.py -> aoi_capacity/utils/paths.py -> aoi_capacity/devices.py`

## Communities (208 total, 48 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.02
Nodes (110): ALL_TABS, Animation(), B(), barsColor(), barsCtl(), barsGeom(), barsListScene(), barsMake() (+102 more)

### Community 1 - "Community 1"
Cohesion: 0.04
Nodes (54): _add_report(), _cache_of(), _cli_config(), _count_nas_reads(), count(), spy(), spy_bytes(), _count_report_reads() (+46 more)

### Community 2 - "Community 2"
Cohesion: 0.06
Nodes (90): _a(), a(), Aa(), Ae(), Ao(), _assertThisInitialized(), Ba(), be() (+82 more)

### Community 3 - "Community 3"
Cohesion: 0.05
Nodes (47): ini_roots_for(), _IniMemo, issue_text(), job_folder_variants(), parse_report(), rows_for_report(), split_job_setup(), _backup_ini() (+39 more)

### Community 4 - "Community 4"
Cohesion: 0.05
Nodes (43): _assign_device_keys(), cache_status(), _collect(), advance_finished(), checkpoint(), flush_read(), log_seen(), merge() (+35 more)

### Community 5 - "Community 5"
Cohesion: 0.06
Nodes (77): applyDate(), barsHtml(), bringToFront(), calloutW(), clock(), closeTop(), cnt(), collectChip() (+69 more)

### Community 6 - "Community 6"
Cohesion: 0.04
Nodes (40): _card(), _lot_rows(), meta(), _okw(), _rdl(), screen(), test_attention_concept_is_gone_and_old_dashboard_settings_are_ignored(), test_device_popup_follows_the_list_order_and_separates_no_record_from_idle() (+32 more)

### Community 7 - "Community 7"
Cohesion: 0.03
Nodes (36): _advance_cursor(), cached_days(), CacheUnreadable, _check_range(), _collect_log(), _entry_sort_stamp(), _fold_rows(), is_recipe_tab_job() (+28 more)

### Community 8 - "Community 8"
Cohesion: 0.06
Nodes (62): addDays(), buildModel(), buildModelLegacy(), buildModelV3(), causeOf(), causeText(), devPath(), dk() (+54 more)

### Community 9 - "Community 9"
Cohesion: 0.06
Nodes (3): CollectPage, _repolish(), _why_text()

### Community 10 - "Community 10"
Cohesion: 0.09
Nodes (3): _days_text(), make_button(), set_role()

### Community 11 - "Community 11"
Cohesion: 0.06
Nodes (11): MainWindow, _UpdateSignals, _UpdateWorker, NavBar, _repolish(), ask(), error(), info() (+3 more)

### Community 12 - "Community 12"
Cohesion: 0.07
Nodes (28): _backup_roots(), _cache_summary(), _cam_by_key(), _Counter, _drive_host(), fill_gaps_budget_into(), _fill_kla_images_into(), _fill_params_into() (+20 more)

### Community 13 - "Community 13"
Cohesion: 0.07
Nodes (22): family(), q(), q(), lotcore(), q(), core(), q(), build() (+14 more)

### Community 14 - "Community 14"
Cohesion: 0.06
Nodes (34): _batch_from_rows(), cause_field(), failed_batch_row(), _first(), _is_error_row(), _is_placeholder(), is_unmapped_status(), _issue_enc() (+26 more)

### Community 15 - "Community 15"
Cohesion: 0.05
Nodes (24): _pump(), test_closing_during_manual_publish_asks_and_waits_for_it(), test_collect_flow_writes_html_and_updates_status(), test_collect_range_is_editable_and_saved(), test_collect_refuses_out_of_scope_devices(), test_collect_refuses_without_devices(), test_device_check_does_not_mark_the_list_unsaved(), test_gap_card_shows_missing_counts_and_fills_them() (+16 more)

### Community 16 - "Community 16"
Cohesion: 0.07
Nodes (31): collect(), test_on_device_callback_reports_states(), test_plan_run_never_rederives_rows_and_memoizes_by_file_stamp(), test_collect_fixes_performance_values_instead_of_failing(), test_collect_with_bad_scope_raises_before_any_nas_call_and_writes_nothing(), test_collector_reads_params_once_per_report_and_html_carries_them(), test_fill_params_reads_only_wafer_folders_of_reports_without_snapshots(), test_fill_params_skips_a_wafer_folder_rewritten_by_a_later_scan() (+23 more)

### Community 17 - "Community 17"
Cohesion: 0.06
Nodes (24): version_text(), install_excepthook(), wait_orphan_threads(), setup_logging(), log_file(), test_apply_env_sets_hidpi_and_no_webengine_flags(), test_ensure_deps_is_noop_in_dev_tree(), test_setup_logging_writes_to_data_root() (+16 more)

### Community 18 - "Community 18"
Cohesion: 0.08
Nodes (23): check_target(), device_links(), _devices_csv(), fake_payload(), file_url(), guide_page(), hammer(), hold_test() (+15 more)

### Community 19 - "Community 19"
Cohesion: 0.06
Nodes (7): _c(), DeviceStrip, _left_text(), LoadingOverlay, ProgressStrip, _PulseDot, _state_label()

### Community 20 - "Community 20"
Cohesion: 0.07
Nodes (30): cache_failures(), clamp_days(), _dev_name(), device_facts(), fetch_content(), file_path_of(), gather(), is_failure_record() (+22 more)

### Community 21 - "Community 21"
Cohesion: 0.07
Nodes (27): _age_text(), collect_kla(), merge(), p1(), p2(), p3(), p3p(), _fmt() (+19 more)

### Community 22 - "Community 22"
Cohesion: 0.08
Nodes (25): check_or_raise(), ConfigError, fatal(), is_single_name(), normalize_config(), parse_bool(), parse_int(), Problem (+17 more)

### Community 23 - "Community 23"
Cohesion: 0.08
Nodes (25): _att(), _lot_keys(), _lot_pick(), _lot_screen(), test_lot_list_label_is_kla_name_with_camtek_code_and_search_stays_inside_words(), test_lot_tab_cards_count_distinct_wafers_and_skip_test_errors(), test_lot_tab_counts_rows_it_cannot_group_and_duplicate_ids(), test_lot_tab_groups_by_wafer_id_not_by_name_and_follows_devices() (+17 more)

### Community 24 - "Community 24"
Cohesion: 0.06
Nodes (31): _cache_device(), _carry_over(), _check(), newest_of(), read_again(), read_one(), read_raw(), _decode_report() (+23 more)

### Community 25 - "Community 25"
Cohesion: 0.08
Nodes (28): publish_full(), publish_lot(), embedded(), _cfg(), _fake_runs(), _publish_cfg(), test_data_file_replace_retries_a_brief_lock_and_stale_tmp_goes_first(), test_full_and_lot_publish_do_not_touch_each_others_data() (+20 more)

### Community 26 - "Community 26"
Cohesion: 0.06
Nodes (27): _assets_snapshot(), _fingerprint(), _load(), _on(), _package_assets_untouched(), test_build_paths_leave_the_package_folder_untouched(), test_default_temp_js_sits_next_to_the_template(), test_dev_requirements_declare_yaml_and_playwright_but_runtime_does_not() (+19 more)

### Community 27 - "Community 27"
Cohesion: 0.08
Nodes (30): _ci_gate(), _is_full_sha(), _extract(), _fail_move_when(), _loose_app(), _run(), _runs(), _serve_runs() (+22 more)

### Community 28 - "Community 28"
Cohesion: 0.09
Nodes (22): collect_one(), copy_ini_for(), copy_report(), diagnose(), find_subdir(), list_folder(), lot_marks(), lot_parts() (+14 more)

### Community 29 - "Community 29"
Cohesion: 0.09
Nodes (40): behindAt(), calloutFit(), canAnim(), countUp(), deckSnap(), enterAnim(), enterView(), Flip() (+32 more)

### Community 30 - "Community 30"
Cohesion: 0.10
Nodes (17): list_top(), lot_table(), main(), parse_result(), parse_ts(), pick_copies(), pick_lots(), read_head() (+9 more)

### Community 31 - "Community 31"
Cohesion: 0.14
Nodes (30): at(), busy(), run(), test_a_wafer_crossing_midnight_is_split_between_the_two_days_and_counted_once(), test_an_untimed_error_takes_the_uncovered_minutes_of_its_batch_window(), test_collection_day_denominator_is_the_last_record_of_all_devices(), test_day_falls_back_to_the_last_data_day_when_the_collection_day_has_no_data(), test_default_profile_is_product_with_the_four_rules_on_and_constants_match() (+22 more)

### Community 32 - "Community 32"
Cohesion: 0.10
Nodes (6): P(), card2(), card(), fmt(), ok(), pick()

### Community 33 - "Community 33"
Cohesion: 0.09
Nodes (23): _check_zip_entries(), _default_branch(), _describe_err(), _http_get(), _is_ssl_verify_error(), latest_commit(), _latest_self_healing(), _latest_via_api() (+15 more)

### Community 34 - "Community 34"
Cohesion: 0.11
Nodes (27): make_cfg(), unfold(), _cache_of(), _count_htm_reads(), spy(), _csv(), _fingerprint(), _raw() (+19 more)

### Community 35 - "Community 35"
Cohesion: 0.05
Nodes (16): _active(), test_date_controls_keep_day_inside_the_visible_period(), test_device_popup_focus_inert_tab_trap_and_escape_return(), test_error_popup_type_popup_trend_and_report_tab(), test_error_probability_metric_shows_ratio_of_error_attempts(), test_error_tab_period_popup_filters_and_no_total_link(), test_heavy_tab_indexes_are_built_in_idle_time_after_load(), test_motion_hooks_lottie_countup_sweep_and_recede() (+8 more)

### Community 36 - "Community 36"
Cohesion: 0.08
Nodes (19): _attach_dirs(), backup_cutoff(), _candidates(), _dedupe_sort(), device_id(), dir_key(), _dirs_of(), display_name() (+11 more)

### Community 37 - "Community 37"
Cohesion: 0.11
Nodes (23): cache_file(), data_root(), devices_csv_path(), _ensure_dir(), output_dir(), output_html(), prefs_file(), load() (+15 more)

### Community 38 - "Community 38"
Cohesion: 0.10
Nodes (37): avg(), cmpDev(), crCell(), crSummary(), crTip(), devSortKey(), exFam(), f0() (+29 more)

### Community 39 - "Community 39"
Cohesion: 0.07
Nodes (18): job_alias(), model_version(), rules(), section(), text(), _numbers(), test_decision_numbers_are_unique_and_unbroken(), test_hook_reads_the_korean_file_name_correctly() (+10 more)

### Community 40 - "Community 40"
Cohesion: 0.09
Nodes (36): afterPaint(), bootPhase(), errorPanel(), gunzip64(), gzip64(), init(), layoutPairLabels(), loadDemo() (+28 more)

### Community 41 - "Community 41"
Cohesion: 0.12
Nodes (23): plan_run(), RunPlan, as_old_cache(), test_plan_run_reports_first_then_incremental(), _cache(), _sec_rows(), test_fill_gaps_fills_scan_ratio_from_wafer_folder_only_and_marks_reports(), test_fill_gaps_leaves_value_empty_when_folder_was_rewritten_later() (+15 more)

### Community 42 - "Community 42"
Cohesion: 0.09
Nodes (17): assert_local(), _drop_stale_tmp(), _ensure_lnk(), Kind, latest_text(), lnk_target(), make_lnk(), _pointed_name() (+9 more)

### Community 43 - "Community 43"
Cohesion: 0.10
Nodes (20): check_rows(), _cfg(), _cursor_of(), _embedded(), test_auto_row_finds_allowed_machines_without_listing_the_share(), test_auto_row_pointing_at_an_out_of_scope_machine_itself_is_blocked(), test_check_rows_reports_out_of_scope_without_touching(), test_cli_run_stays_in_scope() (+12 more)

### Community 44 - "Community 44"
Cohesion: 0.09
Nodes (7): _card(), _date_edit(), _GapRow, _label(), ModeCard, _row(), _tool()

### Community 45 - "Community 45"
Cohesion: 0.07
Nodes (12): _fingerprint(), nas(), _report(), test_a_report_without_a_lot_never_lists_the_setup_folder(), test_device_roots_are_listed_near_the_top_of_the_file(), test_diagnose_points_at_an_unexpected_report_folder_name(), test_loadport_placeholder_is_not_taken_as_the_lot(), test_lot_suffix_split() (+4 more)

### Community 46 - "Community 46"
Cohesion: 0.08
Nodes (30): concurrency, cancel-in-progress, group, SHA, permissions, runs-on, steps, jobs (+22 more)

### Community 47 - "Community 47"
Cohesion: 0.11
Nodes (17): kla_name(), missed_in_scope(), resolve_devices(), allowed_keys(), allows_row(), describe(), is_allowed(), is_kla() (+9 more)

### Community 48 - "Community 48"
Cohesion: 0.12
Nodes (20): load_config(), main(), _print(), _progress_printer(), cb(), rerun_args(), rerun_without_update(), _bat() (+12 more)

### Community 49 - "Community 49"
Cohesion: 0.07
Nodes (11): test_boot_screen_runs_before_the_data_and_moves_on_the_compositor_only(), test_browser_never_reads_the_nas_itself(), test_light_only_theme(), test_links_to_new_tabs_have_no_opener(), test_no_network_use_at_all(), test_removed_features_stay_removed(), test_screen_terms_are_the_design_terms_and_old_ones_are_gone(), test_the_dialogs_have_accessible_names() (+3 more)

### Community 50 - "Community 50"
Cohesion: 0.11
Nodes (15): default_root(), file_digest(), _jobs(), _lot_open_lines(), _lot_open_result(), _make_dir(), _move(), _one() (+7 more)

### Community 51 - "Community 51"
Cohesion: 0.22
Nodes (25): deps_blocked(), download_and_apply(), last_error(), _app(), _branch_zip(), _exe_install(), _fake_pip(), _serve() (+17 more)

### Community 52 - "Community 52"
Cohesion: 0.14
Nodes (16): copy_app_tree(), _copytree(), _default_branch_name(), _fetch_runtime(), _git_head(), _import_app_module(), _isolated(), missing_packages() (+8 more)

### Community 53 - "Community 53"
Cohesion: 0.13
Nodes (14): _make_nas(), _report(), _snapshot(), test_all_never_exceeds_ten_zip_parts(), test_all_reads_every_lot_in_window_bundles_results_and_dedups_params_across_lots(), test_all_tops_up_sparse_jobs_from_older_lots(), put(), test_collects_read_only_dedups_and_splits() (+6 more)

### Community 54 - "Community 54"
Cohesion: 0.13
Nodes (16): with_dirs(), make_device(), _case_insensitive_isdir(), _cfg(), _many_devices(), _snapshot(), test_backup_cutoff_reads_every_folder_name_seen_on_30_machines(), test_backups_that_differ_only_by_case_or_separator_are_deduped_and_live_folder_kept_first() (+8 more)

### Community 55 - "Community 55"
Cohesion: 0.15
Nodes (16): deps_installed(), deps_marker(), ensure_deps(), pip_install_cmd(), req_fingerprint(), req_lines(), write_deps_marker(), _root() (+8 more)

### Community 56 - "Community 56"
Cohesion: 0.15
Nodes (12): CollectorSignals, CollectorWorker, _collect_signals(), test_csv_lock_completes_with_warnings_not_failed(), locked(), test_failure_is_reported_not_raised(), test_full_publish_result_reaches_the_done_result(), test_html_lock_is_still_reported_as_failure() (+4 more)

### Community 57 - "Community 57"
Cohesion: 0.10
Nodes (8): hook(), is_dark_mode(), host_for(), _native(), notice(), _scrim_color(), SheetHost, _toggle()

### Community 58 - "Community 58"
Cohesion: 0.10
Nodes (14): _batch(), _clean_batches(), _hhmm(), test_report_popup_marks_slow_batches_by_time_per_wafer_not_by_batch_length(), test_report_tab_counts_a_batch_that_crosses_midnight_once(), test_report_tab_defect_is_the_per_wafer_median_with_the_mean_in_small_text(), test_report_tab_first_card_is_the_device_median_like_the_bars(), test_report_tab_judges_time_per_wafer_within_each_device_not_across_the_fleet() (+6 more)

### Community 59 - "Community 59"
Cohesion: 0.17
Nodes (19): build_exe(), clean_stale_output(), _default_run(), _dir_size_mb(), _ensure_venv(), exe_out_dirname(), import_probe_cmd(), _load_portable_impl() (+11 more)

### Community 60 - "Community 60"
Cohesion: 0.11
Nodes (19): _list_files(), ms_since(), now_s(), op_isdir(), op_isfile(), op_open_read(), op_os_read_once(), op_stat() (+11 more)

### Community 61 - "Community 61"
Cohesion: 0.13
Nodes (15): default_devices_csv(), ensure_user_files(), install_root(), logo_path(), _project_root(), resource_path(), template_path(), test_cli_never_execs() (+7 more)

### Community 62 - "Community 62"
Cohesion: 0.14
Nodes (14): _ask(), _ask_int(), _ask_levels(), _ask_yes(), file_times(), _ft(), interactive(), main() (+6 more)

### Community 63 - "Community 63"
Cohesion: 0.12
Nodes (11): decode(), _group_of(), _keep(), normalize(), parse_ini(), parse_rtp(), prune_blobs(), recipe_names() (+3 more)

### Community 64 - "Community 64"
Cohesion: 0.15
Nodes (12): blob_key(), load(), read_bytes(), sample_path(), sha256(), sample(), sample(), sample() (+4 more)

### Community 65 - "Community 65"
Cohesion: 0.10
Nodes (8): eta(), eta_text(), Collapsible, ensure_html(), exists(), html_path(), last_collect_time(), test_ensure_html_creates_openable_file_without_collecting()

### Community 66 - "Community 66"
Cohesion: 0.09
Nodes (5): _DaysWorker, _GapFillWorker, _HtmlOnlyWorker, _PlanWorker, _PublishWorker

### Community 67 - "Community 67"
Cohesion: 0.09
Nodes (14): ctx, fs, html, input, js, path, stub(), vm (+6 more)

### Community 68 - "Community 68"
Cohesion: 0.17
Nodes (15): _add(), _cache(), _fake_lister(), _name_for(), _reports(), test_backfill_and_recover_always_list_everything(), test_full_listing_interval_defaults_to_seven_days_and_is_configurable(), age_full_listing() (+7 more)

### Community 69 - "Community 69"
Cohesion: 0.20
Nodes (15): _bundle(), _layout(), _marker(), _mk(), test_first_run_uses_the_console_python(), test_later_runs_are_windowless(), test_missing_console_python_falls_back_to_pythonw(), test_swap_applies_pending_update() (+7 more)

### Community 70 - "Community 70"
Cohesion: 0.13
Nodes (15): probe(), probe(), _found(), _has_report(), _is_kla_root(), _norm_root(), _probe_auto(), reconnect() (+7 more)

### Community 71 - "Community 71"
Cohesion: 0.13
Nodes (16): _unc_for_drive(), allocate(), Canary, log(), real_collect_summary(), _run(), run_cmd(), _run_level() (+8 more)

### Community 72 - "Community 72"
Cohesion: 0.15
Nodes (9): main(), measure(), old_write_html(), rss_mb(), timed(), changed_files(), check(), is_code() (+1 more)

### Community 73 - "Community 73"
Cohesion: 0.11
Nodes (11): bootCore(), S, bootScene(), assign(), build(), lotFrame(), waferLayout(), makeLib() (+3 more)

### Community 74 - "Community 74"
Cohesion: 0.10
Nodes (13): range_name(), write_html(), test_write_html_rejects_template_without_exactly_one_data_slot(), _lock_replace_for(), test_csv_locked_by_excel_writes_html_and_returns_a_structured_warning(), test_csv_programming_error_is_not_swallowed(), test_html_write_failure_is_still_a_failure_and_cleans_its_tmp(), test_locked_cache_is_not_treated_as_corrupt() (+5 more)

### Community 76 - "Community 76"
Cohesion: 0.16
Nodes (12): apply_to_app(), colors(), normalize_color_mode(), palettes(), parse_template_tokens(), render_qss(), set_color_mode(), styled_qapp() (+4 more)

### Community 77 - "Community 77"
Cohesion: 0.14
Nodes (4): SettingsPage, hrow(), pub_row(), NoWheelSpinBox

### Community 78 - "Community 78"
Cohesion: 0.10
Nodes (13): fake_nas(), _no_startup_side_effects(), qapp(), _qt_app(), _no_real_subprocess(), fake_win(), scoped_nas(), fixture() (+5 more)

### Community 79 - "Community 79"
Cohesion: 0.12
Nodes (9): _fake_out(), _load(), test_run_build_lite_with_fakes(), test_verify_checks_pass_on_valid_lite_output(), test_verify_full_requires_packages_and_marker(), test_verify_lite_rejects_marker_and_internal(), test_verify_rejects_big_launcher_and_missing_template_placeholder(), test_version_stamp_json() (+1 more)

### Community 80 - "Community 80"
Cohesion: 0.12
Nodes (12): categories(), find_subdir(), is_placeholder(), name_day(), norm_root(), read_bytes(), scan_dirs(), survey_device() (+4 more)

### Community 81 - "Community 81"
Cohesion: 0.16
Nodes (10): candidates(), download_dirs(), load(), normalize(), _read(), _shell_downloads(), test_load_picks_the_latest_saved_among_data_folder_and_downloads(), test_normalize_drops_bad_and_duplicate_entries() (+2 more)

### Community 82 - "Community 82"
Cohesion: 0.11
Nodes (11): expand_roots(), is_under(), normalize(), roots_for_cfg(), _share_root(), test_device_index_exact_hits_and_legacy_path_fallback_agree_with_linear_search(), linear(), spy() (+3 more)

### Community 83 - "Community 83"
Cohesion: 0.19
Nodes (14): apply(), empty_store(), put(), snapshot(), test_param_tab_unpacks_a_job_on_demand_and_marks_differing_cells(), _store(), _meta(), _snap() (+6 more)

### Community 84 - "Community 84"
Cohesion: 0.13
Nodes (11): _gzip64(), _build_html(), _embedded(), _fixture_rows(), _open_quiet(), page(), test_boot_screen_covers_four_seconds_then_reveals_the_real_screen(), test_brand_mark_has_no_tile_and_replays_every_10_seconds() (+3 more)

### Community 85 - "Community 85"
Cohesion: 0.16
Nodes (11): devices_from_csv(), devices_from_rows(), discover_devices(), _discover_under(), _log(), _pmap(), _pool_size(), assert_valid() (+3 more)

### Community 86 - "Community 86"
Cohesion: 0.15
Nodes (11): _ansi(), _enabled(), _lnk_current(), _lnk_has(), _lnk_points_to(), publish_after_collect(), _run_one(), _same_folder() (+3 more)

### Community 87 - "Community 87"
Cohesion: 0.18
Nodes (7): _default_run(), test_extract_script_runs_on_the_product_sample(), test_js_classification_matches_python_and_the_fixture(), git_sha(), main(), measure(), model_version()

### Community 88 - "Community 88"
Cohesion: 0.13
Nodes (11): _cache(), _picked(), test_bulk_listing_failure_falls_back_to_scandir(), test_file_growing_while_read_is_not_truncated(), test_full_listing_uses_the_bulk_lister_and_picks_the_same_reports(), test_missing_and_directory_raise_the_same_kinds_as_before(), test_os_open_in_nas_guard_is_read_only(), test_read_bytes_matches_builtin_open() (+3 more)

### Community 89 - "Community 89"
Cohesion: 0.22
Nodes (13): _cfg(), _files(), _make_cache(), _meta_of(), test_one_button_opens_both_files_in_turn_and_collects_the_results(), browser(), test_one_button_stop_while_waiting(), test_one_button_without_a_download_asks_for_the_band_numbers() (+5 more)

### Community 90 - "Community 90"
Cohesion: 0.18
Nodes (12): _full(), local(), _make_zip(), _patch_download(), test_git_update_reports_already_up_to_date(), test_git_update_stops_when_working_tree_is_dirty(), fake_git(), test_main_uses_zip_when_folder_is_not_a_git_checkout() (+4 more)

### Community 91 - "Community 91"
Cohesion: 0.16
Nodes (9): _stage_tree(), _verify_staged(), _write_version(), _write_version_to(), _fake_repo(), test_github_archive_contains_only_deploy_files(), test_staging_real_tree_passes_verification_and_top_level_equals_allow_list(), test_staging_top_level_equals_allow_list_even_with_junk_in_source_root() (+1 more)

### Community 92 - "Community 92"
Cohesion: 0.14
Nodes (7): isolated_data(), pytest_collection_modifyitems(), set_home(), shard_pick(), _It, test_shards_partition_all_tests_exactly(), test_render_issue_rows_fills_new_rows_only_and_never_mutates_or_touches_old_rows()

### Community 93 - "Community 93"
Cohesion: 0.16
Nodes (8): test_tab_indicator_moves_like_a_body_dragged_by_its_front(), _fingerprint(), _load(), test_build_produces_one_closed_file_whose_logic_parses(), test_build_writes_only_where_it_is_told(), test_camel_attrs_are_encoded_only_in_markup_not_in_the_script(), test_offline_variant_waits_for_window_data_instead_of_fetching(), _tracked_design_files_untouched()

### Community 94 - "Community 94"
Cohesion: 0.15
Nodes (11): kla_nas(), klarf(), make_kla(), wafer(), test_collect_reads_kla_once_per_wafer_folder_and_builds_rows(), test_each_kla_device_keeps_its_own_seen_to_and_quiet_run_saves_nothing(), test_in_scope_device_that_could_not_be_reached_is_reported(), test_kla_outside_scope_is_never_touched() (+3 more)

### Community 95 - "Community 95"
Cohesion: 0.15
Nodes (7): password_files(), read_credentials(), _remote_of(), _win_connect(), _files(), _string_literals(), test_no_korean_string_literals_outside_i18n()

### Community 96 - "Community 96"
Cohesion: 0.14
Nodes (9): check(), Stopped, wait_download(), _Clock, _result(), stop(), test_wait_download_finds_the_tokened_file_and_skips_others(), sleep() (+1 more)

### Community 97 - "Community 97"
Cohesion: 0.18
Nodes (10): _bundled_python(), _discard(), _ensure_deps(), _file_text(), _move(), _promote_in_place(), _remove(), _requirements_differ() (+2 more)

### Community 98 - "Community 98"
Cohesion: 0.26
Nodes (9): download(), git(), git_update(), is_git_repo(), main(), _opener(), repo_root(), say() (+1 more)

### Community 99 - "Community 99"
Cohesion: 0.13
Nodes (11): _load_resume(), read_cache_file(), _read_cache_text(), _unfold_rows(), test_cache_rows_are_folded_on_disk_and_come_back_exactly(), test_first_run_reads_everything_and_second_run_reads_nothing(), test_save_cache_validates_what_it_wrote_and_uses_a_unique_tmp(), _cache_rows() (+3 more)

### Community 100 - "Community 100"
Cohesion: 0.19
Nodes (7): unpack(), build(), bundle_template(), encode_camel_attrs(), main(), offline_variant(), _res()

### Community 101 - "Community 101"
Cohesion: 0.18
Nodes (5): dur_text(), CollectResult, _publish_why(), test_outcome_items_group_publish_failures_by_reason_and_offer_the_next_step(), test_stale_token_signals_are_ignored()

### Community 102 - "Community 102"
Cohesion: 0.15
Nodes (12): check_for_update(), deps_changed(), _gate_info(), _install_root(), manual_check(), _pending_dir(), update_pending(), test_check_and_manual_hold_when_ci_not_passed() (+4 more)

### Community 104 - "Community 104"
Cohesion: 0.17
Nodes (10): _app_root(), current_version(), ensure_version_file(), _git_head(), _git_head_ref(), _identity(), is_git_checkout(), _version_file() (+2 more)

### Community 105 - "Community 105"
Cohesion: 0.15
Nodes (9): em(), pt(), bt(), bt(), flatten(), full(), num(), same() (+1 more)

### Community 106 - "Community 106"
Cohesion: 0.18
Nodes (10): agg(), card(), cell(), fmt(), img(), load(), row(), scene_fps() (+2 more)

### Community 107 - "Community 107"
Cohesion: 0.21
Nodes (9): f0(), f1(), grade(), img(), mainok(), mrow(), rec(), t2card() (+1 more)

### Community 108 - "Community 108"
Cohesion: 0.18
Nodes (9): decode(), decrypt_bytes(), _enc_secret(), encrypt_bytes(), is_bundle(), _keystream(), main(), parse_args() (+1 more)

### Community 109 - "Community 109"
Cohesion: 0.23
Nodes (6): collect_lot(), pack_lot_all(), Packer, recipe_mode(), safe(), stamp()

### Community 110 - "Community 110"
Cohesion: 0.19
Nodes (9): params_for_range(), _cfg(), _old_rows_for_range(), _old_wafer_key(), _rows(), test_params_job_memo_gives_the_same_bundle_for_30_and_90_day_windows(), test_range_picks_the_same_row_objects_in_the_same_order_as_before(), test_three_collection_end_html_are_byte_identical_with_or_without_shared_prep() (+1 more)

### Community 111 - "Community 111"
Cohesion: 0.13
Nodes (8): build_meta(), items_of(), _canon(), _every(), _file_items(), job_key(), _ounion(), split_unit()

### Community 112 - "Community 112"
Cohesion: 0.20
Nodes (9): _call_name(), _enclosing_function(), _snapshot(), test_assert_local_and_check_cfg(), test_nas_guard_module_has_no_write_helpers(), test_publish_module_writes_only_in_guarded_functions(), test_static_every_write_function_guards_first(), test_static_write_calls_only_in_allowed_functions() (+1 more)

### Community 113 - "Community 113"
Cohesion: 0.18
Nodes (8): ensure_camtek_rows(), ensure_kla_rows(), read_devices_csv(), write_devices_csv(), test_read_csv_cp949_and_utf8_and_aliases(), test_read_csv_without_header_and_comments(), test_write_then_read_roundtrip(), test_existing_devices_csv_gets_the_eight_kla_rows_once()

### Community 114 - "Community 114"
Cohesion: 0.19
Nodes (8): app_icon(), raw_stub_url(), shortcut_bytes(), shortcut_text(), stub_url(), write_shortcut(), test_publish_removes_our_old_share_icon_only(), test_shortcut_points_at_the_stub_with_an_encoded_file_url()

### Community 115 - "Community 115"
Cohesion: 0.20
Nodes (8): resolver(), _dns(), _snapshot(), test_other_share_on_same_server_is_allowed_but_noted(), test_read_devices_and_links(), test_refuses_under_device_root_and_same_share_in_any_spelling(), test_run_stops_without_devices_csv_unless_told(), test_run_writes_only_inside_probe_dir_and_clean_removes_only_own_files()

### Community 116 - "Community 116"
Cohesion: 0.23
Nodes (6): _FakeBuild, _out(), _polluted(), test_no_zip_when_verification_fails(), test_polluted_dist_ships_no_cache_log_or_backup_but_keeps_runtime(), test_zip_layout_and_instructions()

### Community 117 - "Community 117"
Cohesion: 0.22
Nodes (6): app_paths(), _error(), launch_cmd(), Layout, main(), swap_pending()

### Community 118 - "Community 118"
Cohesion: 0.19
Nodes (6): content_sha(), entries(), test_every_archived_file_matches_its_original_fingerprint(), test_everything_under_archive_is_listed(), test_manifest_has_entries_and_no_duplicates(), test_no_compiled_python_is_tracked()

### Community 119 - "Community 119"
Cohesion: 0.23
Nodes (9): _launch(), _meta(), page_factory(), _open(), _rows(), test_self_test_band_reports_open_time_and_no_errors(), test_self_test_downloads_one_result_file_with_the_token(), test_without_a_token_the_self_test_downloads_nothing() (+1 more)

### Community 120 - "Community 120"
Cohesion: 0.32
Nodes (7): fetch_map(), _git(), main(), map_commit(), run(), stale_files(), _write_python_hint()

### Community 121 - "Community 121"
Cohesion: 0.21
Nodes (3): Deadline, OpRecorder, real_collect_runs()

### Community 122 - "Community 122"
Cohesion: 0.26
Nodes (6): _decrypt(), import_zips(), man(), read(), _open_zips(), _wanted()

### Community 123 - "Community 123"
Cohesion: 0.23
Nodes (8): _open_rows_page(), rdl2_page(), rdl_page(), _rdl_rows(), add(), _row(), test_lot_search_list_never_scrolls_sideways(), _ts()

### Community 124 - "Community 124"
Cohesion: 0.29
Nodes (7): _cfg(), _embedded(), _model(), test_a_chosen_period_draws_only_its_days_and_matches_the_whole_file(), test_default_html_is_the_last_html_days_of_the_data_in_one_file(), test_html_from_cache_needs_no_nas_and_keeps_report_paths(), test_html_only_tells_why_it_is_slow_when_rules_changed()

### Community 125 - "Community 125"
Cohesion: 0.24
Nodes (9): engineCore(), S, engineScene(), assign(), build(), makeLib(), curl(), noise() (+1 more)

### Community 126 - "Community 126"
Cohesion: 0.30
Nodes (8): collect_files(), instructions_text(), _load_build_module(), main(), make_zip(), read_version(), should_include(), zip_basename()

### Community 127 - "Community 127"
Cohesion: 0.27
Nodes (9): pick(), run(), collect_one(), done_ok(), limit_reached(), run_all(), run_wide(), take() (+1 more)

### Community 128 - "Community 128"
Cohesion: 0.33
Nodes (11): navBox(), navCancel(), navGo(), navInd(), navNow(), navParts(), navRest(), navSet() (+3 more)

### Community 129 - "Community 129"
Cohesion: 0.22
Nodes (9): category(), ac(), flatten(), full(), norm(), num(), q(), same() (+1 more)

### Community 130 - "Community 130"
Cohesion: 0.29
Nodes (7): _git(), _load(), repos(), test_fetches_the_map_into_graphify_out_only(), test_lists_files_the_map_does_not_cover_yet(), test_offline_without_a_map_fails_clearly(), test_unreachable_remote_falls_back_to_the_existing_map()

### Community 131 - "Community 131"
Cohesion: 0.25
Nodes (5): _git(), _load(), test_check_requires_the_doc_only_when_code_changed(), test_code_paths_match_the_opt_in_hook(), test_main_looks_at_the_merge_base_range_not_only_the_last_commit()

### Community 132 - "Community 132"
Cohesion: 0.18
Nodes (10): env, PIP_DISABLE_PIP_VERSION_CHECK, jobs, progress-doc, name, permissions, contents, if (+2 more)

### Community 133 - "Community 133"
Cohesion: 0.29
Nodes (11): steps, steps, AOI_SHARD, QT_QPA_PLATFORM, steps, env, id, name (+3 more)

### Community 134 - "Community 134"
Cohesion: 0.22
Nodes (9): analyze(), _diff(), dist(), _dt_of(), med_ci(), parse_ini_bytes(), pct(), stage_times() (+1 more)

### Community 135 - "Community 135"
Cohesion: 0.20
Nodes (6): CollectCancelled, RebuildRejected, test_run_raises_the_earliest_error_and_stops_taking_new_work(), fn(), test_run_spreads_work_across_nas_groups_and_keeps_input_order(), fn()

### Community 136 - "Community 136"
Cohesion: 0.24
Nodes (5): _emb_json(), _payload(), _payload_join(), _old_embed(), test_embed_and_payload_match_the_old_copy_then_fold_then_dump()

### Community 137 - "Community 137"
Cohesion: 0.24
Nodes (6): estimate_run_sec(), estimate_sec(), _median(), _plan_etas(), test_estimate_sec_uses_recent_measurements_else_rough_default(), test_small_runs_do_not_inflate_the_per_report_estimate()

### Community 138 - "Community 138"
Cohesion: 0.20
Nodes (6): migrate(), _norm_dir(), test_v11_moves_only_the_ip_share_default_publish_folders_back_to_conder_scan(), test_v12_moves_only_the_old_default_publish_folders_to_ht_lim(), test_v13_moves_the_ht_lim_root_default_into_the_lot_folder(), test_v9_does_not_expand_an_explicit_scope_saved_at_v8()

### Community 139 - "Community 139"
Cohesion: 0.20
Nodes (6): globals_(), run_raw(), test_kla_tb500_job_names_are_shortened_for_display_only(), test_recipe_lot_unit_verdict_shows_per_day_throughput_and_hour_labels(), test_unfold_rejects_out_of_range_pool_index_and_duplicate_columns(), ts()

### Community 140 - "Community 140"
Cohesion: 0.33
Nodes (5): build(), graphify_cmds(), inline_scripts(), main(), write_inline_js()

### Community 142 - "Community 142"
Cohesion: 0.22
Nodes (4): HtmlPrep, decode_text(), _read_all(), read_text()

### Community 143 - "Community 143"
Cohesion: 0.22
Nodes (5): NasWriteRefused, error_kind(), run_one(), test_publish_error_kind_names_the_reason(), __init__()

### Community 144 - "Community 144"
Cohesion: 0.22
Nodes (5): _open_recipe(), test_recipe_close_point_labels_do_not_overlap(), test_recipe_device_row_opens_popup_with_keyboard_and_row_stays_same_node(), test_recipe_how_summary_and_details_are_accessible(), test_recipe_no_match_clearly_identifies_retained_or_empty_detail()

### Community 145 - "Community 145"
Cohesion: 0.28
Nodes (3): tripwire(), wrap(), Tripwire

### Community 146 - "Community 146"
Cohesion: 0.25
Nodes (9): name, runs-on, strategy, timeout-minutes, strategy, browser, shard, fail-fast (+1 more)

### Community 147 - "Community 147"
Cohesion: 0.25
Nodes (3): find_pattern(), FoundEntry, _Stat

### Community 148 - "Community 148"
Cohesion: 0.54
Nodes (6): _example(), _public(), test_every_default_config_key_is_in_the_example_or_explicitly_excused(), test_example_loads_through_the_cli_loader(), test_example_public_keys_are_a_subset_of_default_config_with_the_same_types(), test_example_scope_and_workers_show_the_real_defaults()

### Community 149 - "Community 149"
Cohesion: 0.39
Nodes (7): BAR_G, BARS_IDLE, barsColor(), barsCtl(), barsGeom(), barsListScene(), barsMake()

### Community 150 - "Community 150"
Cohesion: 0.25
Nodes (8): with, cache, cache-dependency-path, fetch-depth, key, node-version, path, python-version

### Community 152 - "Community 152"
Cohesion: 0.29
Nodes (4): _embed_rows(), g(), test_embedded_rows_are_folded_into_a_string_pool(), test_overkill_tab_lists_devices_and_lot_row_opens_lot_tracking_with_colored_cells()

### Community 153 - "Community 153"
Cohesion: 0.33
Nodes (3): parse_recipe_settings(), read_recipe_settings(), test_read_recipe_settings_takes_the_comment_label_then_the_code_table()

### Community 155 - "Community 155"
Cohesion: 0.29
Nodes (4): fake_run(), fake_run(), _Done, _Full

### Community 156 - "Community 156"
Cohesion: 0.29
Nodes (3): LABELS, PW, TH

### Community 157 - "Community 157"
Cohesion: 0.29
Nodes (4): job_folder_variants(), lot_dir_of(), read_lot_all(), submit()

### Community 158 - "Community 158"
Cohesion: 0.33
Nodes (4): Ca(), Vb(), wb(), Xb()

### Community 160 - "Community 160"
Cohesion: 0.33
Nodes (3): run_all.sh script, run_set.sh script, run_text.sh script

### Community 164 - "Community 164"
Cohesion: 0.40
Nodes (3): test_ini_memo_lets_concurrent_readers_share_one_open(), slow(), test_run_stops_fast_without_waiting_for_slow_reads()

### Community 167 - "Community 167"
Cohesion: 0.50
Nodes (3): test_cancel_before_any_read_leaves_cache_and_output_untouched(), stop(), test_cancel_still_works_while_reading_in_parallel()

### Community 169 - "Community 169"
Cohesion: 0.50
Nodes (4): name, runs-on, timeout-minutes, core

### Community 170 - "Community 170"
Cohesion: 0.50
Nodes (4): on, pull_request, push, branches

### Community 172 - "Community 172"
Cohesion: 0.67
Nodes (3): concurrency, cancel-in-progress, group

## Knowledge Gaps
- **48 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `make_cfg()` connect `Community 34` to `Community 1`, `Community 15`, `Community 16`, `Community 17`, `Community 20`, `Community 22`, `Community 23`, `Community 167`, `Community 41`, `Community 43`, `Community 47`, `Community 54`, `Community 56`, `Community 68`, `Community 70`, `Community 74`, `Community 85`, `Community 88`, `Community 92`, `Community 94`, `Community 99`, `Community 112`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Are the 43 inferred relationships involving `collect()` (e.g. with `run()` and `test_zero_new_rows_but_state_change_still_saves()`) actually correct?**
  _`collect()` has 43 INFERRED edges - model-reasoned connections that need verification._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.016608884947190195 - nodes in this community are weakly interconnected._
- **Why does `CollectPage` connect `Community 9` to `Community 65`, `Community 66`, `Community 37`, `Community 10`, `Community 11`, `Community 44`, `Community 77`, `Community 15`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.040372670807453416 - nodes in this community are weakly interconnected._
- **Why does `MainWindow` connect `Community 11` to `Community 101`, `Community 9`, `Community 10`, `Community 75`, `Community 15`, `Community 17`, `Community 19`, `Community 20`, `Community 56`, `Community 57`?**
  _High betweenness centrality (0.016) - this node is a cross-community bridge._
- **Should `Community 2` be split into smaller, more focused modules?**
  _Cohesion score 0.06251526251526252 - nodes in this community are weakly interconnected._