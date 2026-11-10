import os
import sys
import tempfile
import unittest
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import generate_dataset_verified as gen


class ExtractScenarioContentTests(unittest.TestCase):
    def test_preserves_feature_tags_and_feature_line(self) -> None:
        feature_content = """@data_table
@multiline
Feature: DataTable and Multiline

  Background:
    Given background

  Scenario: data table
    When data table step
      | column1 | column2 |
      | value1  | value2  |
    And passed step

  Scenario: multiline text
    When multiline step
"""

        snippet = gen.extract_scenario_content(feature_content, "data table")

        self.assertIn("@data_table\n@multiline\nFeature: DataTable and Multiline", snippet)
        self.assertIn("Background:\n    Given background", snippet)
        self.assertIn("Scenario: data table", snippet)
        self.assertNotIn("Scenario: multiline text", snippet)

    def test_keeps_only_one_outline_example_row(self) -> None:
        feature_content = """Feature: Outline sample

  Scenario Outline: saving
    Given I submit "<value>"

    Examples:
      | value  |
      | first  |
      | second |
"""

        snippet = gen.extract_scenario_content(
            feature_content,
            "saving",
            scenario_line=8,
            example_row={"value": "first"},
        )

        self.assertIn('Scenario Outline: saving', snippet)
        self.assertIn('| first  |', snippet)
        self.assertNotIn('| second |', snippet)

    def test_preserves_background_docstring_with_tag_like_lines(self) -> None:
        feature_content = """Feature: cucumber task
  Passes arguments on to cucumber

  Background:
    Given the following scenario:
    \"\"\"
    @wip
    Scenario: wipped
    Given wips
    \"\"\"

  Scenario: provide only cucumber options
    When I run flatware with "cucumber -t 'not @wip'"
    Then the output contains the following:
    \"\"\"
    0 scenarios
    0 steps
    \"\"\"
"""

        snippet = gen.extract_scenario_content(
            feature_content,
            "provide only cucumber options",
        )

        self.assertIn('Given the following scenario:\n    """', snippet)
        self.assertIn('@wip', snippet)
        self.assertIn('Scenario: wipped', snippet)
        self.assertIn('Given wips', snippet)
        self.assertIn('Scenario: provide only cucumber options', snippet)


class FeatureFilteringTests(unittest.TestCase):
    def test_skips_alkiln_generated_features(self) -> None:
        feature_path = (
            "docassemble/ALKilnTests/data/sources/_alkiln_generated/"
            "_alkiln_generated_2_1772310437322.feature"
        )

        self.assertTrue(gen.should_skip_feature_path(feature_path))

    def test_rejects_scenario_with_only_then(self) -> None:
        only_then_steps = [{"keyword": "Then", "name": "I see a warning"}]
        only_then_feature = """Feature: Warning only

  Scenario: no given
    Then I see a warning
"""
        self.assertFalse(
            gen.scenario_has_given_or_when_context(only_then_steps, only_then_feature)
        )

    def test_accepts_scenario_with_when_even_without_given(self) -> None:
        when_then_feature = """Feature: Action only

  Scenario: no direct given
    When I run the action
    Then I see the result
"""
        when_then_steps = [
            {"keyword": "When", "name": "I run the action"},
            {"keyword": "Then", "name": "I see the result"},
        ]
        self.assertTrue(gen.scenario_has_given_or_when_context(when_then_steps, when_then_feature))

    def test_accepts_background_given(self) -> None:
        background_given_feature = """Feature: Background only

  Background:
    Given shared setup

  Scenario: no direct given
    Then I see the result
"""
        then_only_steps = [{"keyword": "Then", "name": "I see the result"}]
        self.assertTrue(
            gen.scenario_has_given_or_when_context(then_only_steps, background_given_feature)
        )


class FeaturePathAndOutlineProcessingTests(unittest.TestCase):
    def test_process_report_includes_background_step_definitions_and_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            feature_file = repo_root / "features" / "login.feature"
            background_step_file = repo_root / "features" / "step_definitions" / "background_steps.js"
            scenario_step_file = repo_root / "features" / "step_definitions" / "scenario_steps.js"
            background_system_file = repo_root / "features" / "support" / "setup.js"
            scenario_system_file = repo_root / "features" / "support" / "runner.js"
            report_path = repo_root / "reports.json"

            feature_file.parent.mkdir(parents=True)
            background_step_file.parent.mkdir(parents=True)
            background_system_file.parent.mkdir(parents=True)

            feature_file.write_text(
                """Feature: Login

  Background:
    Given shared setup

  Scenario: happy path
    When I submit the form
    Then I see success
""",
                encoding="utf-8",
            )
            background_step_file.write_text(
                "\n".join(
                    [
                        "const { Given } = require('@cucumber/cucumber');",
                        "const setup = require('../support/setup');",
                        "",
                        "Given('shared setup', function () {",
                        "  setup();",
                        "});",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            scenario_step_file.write_text(
                "\n".join(
                    [
                        "const { When, Then } = require('@cucumber/cucumber');",
                        "const runScenario = require('../support/runner');",
                        "",
                        "When('I submit the form', function () {",
                        "  runScenario();",
                        "});",
                        "",
                        "Then('I see success', function () {});",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            background_system_file.write_text("module.exports = function setup() {};\n", encoding="utf-8")
            scenario_system_file.write_text(
                "module.exports = function runScenario() {};\n",
                encoding="utf-8",
            )

            report_path.write_text(
                json.dumps(
                    [
                        {
                            "uri": "features/login.feature",
                            "name": "Login",
                            "elements": [
                                {
                                    "type": "background",
                                    "keyword": "Background",
                                    "name": "",
                                    "steps": [
                                        {
                                            "keyword": "Given ",
                                            "name": "shared setup",
                                            "match": {
                                                "location": "features/step_definitions/background_steps.js:1"
                                            },
                                            "result": {"status": "passed"},
                                        }
                                    ],
                                },
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "happy path",
                                    "line": 6,
                                    "steps": [
                                        {
                                            "keyword": "When ",
                                            "name": "I submit the form",
                                            "match": {
                                                "location": "features/step_definitions/scenario_steps.js:1"
                                            },
                                            "result": {"status": "passed"},
                                        },
                                        {
                                            "keyword": "Then ",
                                            "name": "I see success",
                                            "match": {
                                                "location": "features/step_definitions/scenario_steps.js:1"
                                            },
                                            "result": {"status": "passed"},
                                        },
                                    ],
                                },
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )

            entries = gen.process_report(
                report_path=str(report_path),
                repo_root=str(repo_root),
                language="nodejs",
            )

            self.assertEqual(len(entries), 1)
            entry = entries[0]

            self.assertEqual(
                {item["path"] for item in entry["step_definitions_files"]},
                {
                    "features/step_definitions/background_steps.js",
                    "features/step_definitions/scenario_steps.js",
                },
            )
            self.assertEqual(
                {item["path"] for item in entry["system_code_files"]},
                {
                    "features/support/setup.js",
                    "features/support/runner.js",
                },
            )
            self.assertEqual(
                [item["step_source"] for item in entry["step_definition_matches"]],
                ["background", "scenario", "scenario"],
            )
            self.assertEqual(
                entry["step_definition_matches"][0]["step_definition"]["path"],
                "features/step_definitions/background_steps.js",
            )
            self.assertEqual(
                entry["step_definition_matches"][1]["step_definition"]["path"],
                "features/step_definitions/scenario_steps.js",
            )

    def test_process_report_prefers_uri_source_path_and_isolates_outline_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            source_feature = repo_root / "src" / "main" / "resources" / "features" / "Reqres.feature"
            compiled_feature = repo_root / "target" / "classes" / "features" / "Reqres.feature"
            step_file = repo_root / "features" / "step_definitions" / "api_steps.js"
            report_path = repo_root / "reports.json"

            source_feature.parent.mkdir(parents=True)
            compiled_feature.parent.mkdir(parents=True)
            step_file.parent.mkdir(parents=True)

            source_feature.write_text(
                """Feature: Reqres API

  Scenario Outline: Fetch user
    Given I request user "<user_id>"
    Then the response is successful

    Examples:
      | user_id |
      | 2       |
      | 3       |
""",
                encoding="utf-8",
            )
            compiled_feature.write_text(
                """Feature: WRONG TARGET COPY

  Scenario: Compiled copy
    Given I should never use this file
""",
                encoding="utf-8",
            )
            step_file.write_text("module.exports = {};\n", encoding="utf-8")

            report_path.write_text(
                json.dumps(
                    [
                        {
                            "uri": "file:src/main/resources/features/Reqres.feature",
                            "name": "Reqres API",
                            "elements": [
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario Outline",
                                    "name": "Fetch user",
                                    "line": 9,
                                    "steps": [
                                        {
                                            "keyword": "Given ",
                                            "name": "I request user \"2\"",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                        {
                                            "keyword": "Then ",
                                            "name": "the response is successful",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                    ],
                                },
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario Outline",
                                    "name": "Fetch user",
                                    "line": 10,
                                    "steps": [
                                        {
                                            "keyword": "Given ",
                                            "name": "I request user \"3\"",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                        {
                                            "keyword": "Then ",
                                            "name": "the response is successful",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                    ],
                                },
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )

            entries = gen.process_report(
                report_path=str(report_path),
                repo_root=str(repo_root),
                language="nodejs",
            )

            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["feature_file"], "src/main/resources/features/Reqres.feature")
            self.assertEqual(entries[1]["feature_file"], "src/main/resources/features/Reqres.feature")
            self.assertIn("Feature: Reqres API", entries[0]["feature_content"])
            self.assertNotIn("WRONG TARGET COPY", entries[0]["feature_content"])
            self.assertIn("| 2       |", entries[0]["feature_content"])
            self.assertNotIn("| 3       |", entries[0]["feature_content"])
            self.assertIn("| 3       |", entries[1]["feature_content"])
            self.assertNotIn("| 2       |", entries[1]["feature_content"])

    def test_process_report_accepts_relative_uri_without_file_scheme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            source_feature = repo_root / "src" / "main" / "resources" / "features" / "Reqres.feature"
            compiled_feature = repo_root / "target" / "classes" / "features" / "Reqres.feature"
            step_file = repo_root / "features" / "step_definitions" / "api_steps.js"
            report_path = repo_root / "reports.json"

            source_feature.parent.mkdir(parents=True)
            compiled_feature.parent.mkdir(parents=True)
            step_file.parent.mkdir(parents=True)

            source_feature.write_text(
                """Feature: Reqres API

  Scenario: Fetch user
    Given I request user "2"
    Then the response is successful
""",
                encoding="utf-8",
            )
            compiled_feature.write_text(
                """Feature: WRONG TARGET COPY

  Scenario: Compiled copy
    Given I should never use this file
""",
                encoding="utf-8",
            )
            step_file.write_text("module.exports = {};\n", encoding="utf-8")

            report_path.write_text(
                json.dumps(
                    [
                        {
                            "uri": "src/main/resources/features/Reqres.feature",
                            "name": "Reqres API",
                            "elements": [
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Fetch user",
                                    "line": 3,
                                    "steps": [
                                        {
                                            "keyword": "Given ",
                                            "name": "I request user \"2\"",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                        {
                                            "keyword": "Then ",
                                            "name": "the response is successful",
                                            "match": {"location": "features/step_definitions/api_steps.js:1"},
                                            "result": {"status": "passed"},
                                        },
                                    ],
                                }
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )

            entries = gen.process_report(
                report_path=str(report_path),
                repo_root=str(repo_root),
                language="nodejs",
            )

            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["feature_file"], "src/main/resources/features/Reqres.feature")
            self.assertIn("Feature: Reqres API", entries[0]["feature_content"])
            self.assertNotIn("WRONG TARGET COPY", entries[0]["feature_content"])

    def test_feature_resolution_prefers_source_over_compiled_and_classpath_shortcuts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            source_test = repo_root / "src" / "test" / "resources" / "features" / "login.feature"
            compiled_test = repo_root / "target" / "test-classes" / "features" / "login.feature"
            source_main = repo_root / "src" / "main" / "resources" / "features" / "Reqres.feature"
            compiled_main = repo_root / "target" / "classes" / "features" / "Reqres.feature"
            source_zucchini = repo_root / "src" / "test" / "resources" / "zucchini-ib.feature"
            compiled_zucchini = repo_root / "target" / "test-classes" / "zucchini-ib.feature"
            source_module = (
                repo_root
                / "qa"
                / "src"
                / "test"
                / "resources"
                / "com"
                / "github"
                / "example"
                / "customer.feature"
            )
            compiled_module = (
                repo_root
                / "qa"
                / "target"
                / "test-classes"
                / "com"
                / "github"
                / "example"
                / "customer.feature"
            )
            source_featurefiles = (
                repo_root
                / "src"
                / "test"
                / "java"
                / "featureFiles"
                / "UserRegistration.feature"
            )
            compiled_featurefiles = (
                repo_root
                / "target"
                / "test-classes"
                / "features"
                / "UserRegistration.feature"
            )

            for path in (
                source_test,
                compiled_test,
                source_main,
                compiled_main,
                source_zucchini,
                compiled_zucchini,
                source_module,
                compiled_module,
                source_featurefiles,
                compiled_featurefiles,
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("Feature: Sample\n", encoding="utf-8")

            resolved_classpath = gen.resolve_feature_file(
                "classpath:features/login.feature",
                str(repo_root),
            )
            canonical_classpath = gen.canonical_feature_file_path(
                "classpath:features/login.feature",
                resolved_classpath,
                str(repo_root),
            )

            resolved_target = gen.resolve_feature_file(
                "target/classes/features/Reqres.feature",
                str(repo_root),
            )
            canonical_target = gen.canonical_feature_file_path(
                "target/classes/features/Reqres.feature",
                resolved_target,
                str(repo_root),
            )

            resolved_basename = gen.resolve_feature_file(
                "zucchini-ib.feature",
                str(repo_root),
            )
            canonical_basename = gen.canonical_feature_file_path(
                "zucchini-ib.feature",
                resolved_basename,
                str(repo_root),
            )

            resolved_module_classpath = gen.resolve_feature_file(
                "classpath:com/github/example/customer.feature",
                str(repo_root),
            )
            canonical_module_classpath = gen.canonical_feature_file_path(
                "classpath:com/github/example/customer.feature",
                resolved_module_classpath,
                str(repo_root),
            )

            resolved_featurefiles_classpath = gen.resolve_feature_file(
                "classpath:features/UserRegistration.feature",
                str(repo_root),
            )
            canonical_featurefiles_classpath = gen.canonical_feature_file_path(
                "classpath:features/UserRegistration.feature",
                resolved_featurefiles_classpath,
                str(repo_root),
            )

            self.assertEqual(resolved_classpath, str(source_test))
            self.assertEqual(canonical_classpath, "src/test/resources/features/login.feature")
            self.assertEqual(resolved_target, str(source_main))
            self.assertEqual(canonical_target, "src/main/resources/features/Reqres.feature")
            self.assertEqual(resolved_basename, str(source_zucchini))
            self.assertEqual(canonical_basename, "src/test/resources/zucchini-ib.feature")
            self.assertEqual(resolved_module_classpath, str(source_module))
            self.assertEqual(
                canonical_module_classpath,
                "qa/src/test/resources/com/github/example/customer.feature",
            )
            self.assertEqual(resolved_featurefiles_classpath, str(source_featurefiles))
            self.assertEqual(
                canonical_featurefiles_classpath,
                "src/test/java/featureFiles/UserRegistration.feature",
            )

    def test_feature_resolution_supports_bdd_test_source_sets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            source_bdd = (
                repo_root
                / "src"
                / "bdd-test"
                / "resources"
                / "com"
                / "arc_e_tect"
                / "blog"
                / "phonebook"
                / "web"
                / "contacts"
                / "add_a_contact.feature"
            )
            compiled_bdd = (
                repo_root
                / "build"
                / "resources"
                / "bddTest"
                / "com"
                / "arc_e_tect"
                / "blog"
                / "phonebook"
                / "web"
                / "contacts"
                / "add_a_contact.feature"
            )

            for path in (source_bdd, compiled_bdd):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("Feature: Phonebook\n", encoding="utf-8")

            feature_uri = "classpath:com/arc_e_tect/blog/phonebook/web/contacts/add_a_contact.feature"
            resolved_classpath = gen.resolve_feature_file(feature_uri, str(repo_root))
            canonical_classpath = gen.canonical_feature_file_path(
                feature_uri,
                resolved_classpath,
                str(repo_root),
            )

            resolved_build = gen.resolve_feature_file(
                "build/resources/bddTest/com/arc_e_tect/blog/phonebook/web/contacts/add_a_contact.feature",
                str(repo_root),
            )
            canonical_build = gen.canonical_feature_file_path(
                "build/resources/bddTest/com/arc_e_tect/blog/phonebook/web/contacts/add_a_contact.feature",
                resolved_build,
                str(repo_root),
            )

            self.assertEqual(resolved_classpath, str(source_bdd))
            self.assertEqual(
                canonical_classpath,
                "src/bdd-test/resources/com/arc_e_tect/blog/phonebook/web/contacts/add_a_contact.feature",
            )
            self.assertEqual(resolved_build, str(source_bdd))
            self.assertEqual(
                canonical_build,
                "src/bdd-test/resources/com/arc_e_tect/blog/phonebook/web/contacts/add_a_contact.feature",
            )


class DeduplicationTests(unittest.TestCase):
    def test_deduplicates_same_repo_feature_and_content(self) -> None:
        entries = [
            {
                "repository": "demo/repo",
                "feature_file": "features/sample.feature",
                "feature_content": "Feature: Sample\n\n  Scenario: One\n    Given first\n",
                "scenario_name": "One",
            },
            {
                "repository": "demo/repo",
                "feature_file": "features/sample.feature",
                "feature_content": "Feature: Sample\n\n  Scenario: One\n    Given first\n",
                "scenario_name": "One duplicated",
            },
            {
                "repository": "demo/repo",
                "feature_file": "features/sample.feature",
                "feature_content": "Feature: Sample\n\n  Scenario: Two\n    Given second\n",
                "scenario_name": "Two",
            },
        ]

        unique_entries, removed = gen.deduplicate_entries(entries)

        self.assertEqual(removed, 1)
        self.assertEqual(len(unique_entries), 2)


class ExclusionTests(unittest.TestCase):
    def test_load_excluded_entries_normalizes_rule_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "excluded.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "repository": "AgileVentures/WebsiteOne",
                            "scenario_name": " Updating a project: success ",
                            "feature_file": "./features/projects/edit_project.feature",
                            "snapshot_slug": "UPDATING_A_PROJECT_SUCCESS_A55EE836",
                        }
                    ]
                ),
                encoding="utf-8",
            )

            rules = gen.load_excluded_entries(str(path))

            self.assertEqual(
                rules,
                [
                    {
                        "repository": "agileventures_websiteone",
                        "scenario_name": "updating a project: success",
                        "feature_file": "features/projects/edit_project.feature",
                        "snapshot_slug": "updating_a_project_success_a55ee836",
                        "reason": "",
                    }
                ],
            )

    def test_is_entry_excluded_respects_feature_file_constraint(self) -> None:
        entry = {
            "repository": "agileventures_websiteone",
            "scenario_name": "Updating a project: success",
            "feature_file": "features/projects/edit_project.feature",
            "feature_content": "Feature: Edit Project\n\n  Scenario: Updating a project: success\n",
        }

        self.assertTrue(
            gen.is_entry_excluded(
                entry,
                [
                    {
                        "repository": "agileventures_websiteone",
                        "scenario_name": "updating a project: success",
                        "feature_file": "features/projects/edit_project.feature",
                        "snapshot_slug": "",
                        "reason": "",
                    }
                ],
            )
        )
        self.assertFalse(
            gen.is_entry_excluded(
                entry,
                [
                    {
                        "repository": "agileventures_websiteone",
                        "scenario_name": "updating a project: success",
                        "feature_file": "features/projects/another.feature",
                        "snapshot_slug": "",
                        "reason": "",
                    }
                ],
            )
        )

    def test_generate_dataset_skips_entries_excluded_by_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "agileventures_websiteone"
            output_path = tmp_path / "dataset.jsonl"

            (repo_path / "features" / "projects").mkdir(parents=True)
            (repo_path / "reports").mkdir(parents=True)

            (repo_path / "features" / "projects" / "edit_project.feature").write_text(
                """Feature: Edit Project

  Scenario: Updating a project: success
    Given a project exists
    When I update the project
    Then the update is saved

  Scenario: Healthy scenario
    Given a project exists
    When I open the project
    Then the page loads
""",
                encoding="utf-8",
            )

            (repo_path / "reports" / "report.json").write_text(
                json.dumps(
                    [
                        {
                            "uri": "features/projects/edit_project.feature",
                            "name": "Edit Project",
                            "elements": [
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Updating a project: success",
                                    "line": 3,
                                    "steps": [
                                        {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                        {"keyword": "When ", "name": "I update the project", "result": {"status": "passed"}},
                                        {"keyword": "Then ", "name": "the update is saved", "result": {"status": "passed"}},
                                    ],
                                },
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Healthy scenario",
                                    "line": 8,
                                    "steps": [
                                        {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                        {"keyword": "When ", "name": "I open the project", "result": {"status": "passed"}},
                                        {"keyword": "Then ", "name": "the page loads", "result": {"status": "passed"}},
                                    ],
                                },
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )

            gen.generate_dataset(
                reports_data=[
                    {
                        "repository": "AgileVentures/WebsiteOne",
                        "normalized_repo_path": str(repo_path),
                        "language": "ruby",
                        "reports_path": ["reports/report.json"],
                    }
                ],
                commands_data=[
                    {
                        "repository": "AgileVentures/WebsiteOne",
                        "valid": True,
                        "commands": ["bundle exec cucumber"],
                    }
                ],
                output_path=str(output_path),
                status_filter="passed",
                excluded_entries=[
                    {
                        "repository": "agileventures_websiteone",
                        "scenario_name": "updating a project: success",
                        "feature_file": "features/projects/edit_project.feature",
                        "snapshot_slug": "",
                        "reason": "known bad snapshot",
                    }
                ],
            )

            lines = output_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)

            entry = json.loads(lines[0])
            self.assertEqual(entry["scenario_name"], "Healthy scenario")


class SnapshotReportTests(unittest.TestCase):
    def test_snapshot_report_status_ignores_stale_full_suite_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            snapshot_dir = tmp_path / "snapshot"
            feature_rel = "features/edit_project.feature"
            report_rel = "reports/report.json"
            feature_path = snapshot_dir / feature_rel
            report_path = snapshot_dir / report_rel

            feature_path.parent.mkdir(parents=True)
            report_path.parent.mkdir(parents=True)

            feature_content = """Feature: Edit Project

  Scenario: Updating a project: success
    Given a project exists
    When I update the project
    Then the update is saved
"""
            feature_path.write_text(feature_content, encoding="utf-8")
            report_path.write_text(
                json.dumps(
                    [
                        {
                            "uri": feature_rel,
                            "name": "Edit Project",
                            "elements": [
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Updating a project: success",
                                    "steps": [
                                        {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                        {"keyword": "When ", "name": "I update the project", "result": {"status": "passed"}},
                                        {"keyword": "Then ", "name": "the update is saved", "result": {"status": "passed"}},
                                    ],
                                },
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Another scenario still in the copied report",
                                    "steps": [
                                        {"keyword": "Given ", "name": "a second scenario exists", "result": {"status": "passed"}},
                                    ],
                                },
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            os.utime(feature_path, (1000, 1000))
            os.utime(report_path, (2000, 2000))

            status = gen.snapshot_report_status(
                {
                    "feature_file": feature_rel,
                    "feature_content": feature_content,
                    "scenario_name": "Updating a project: success",
                    "_source_report_rel": report_rel,
                },
                str(snapshot_dir),
            )

            self.assertIsNone(status)

    def test_generate_dataset_requires_passing_snapshot_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "agileventures_websiteone"
            cache_dir = tmp_path / "cache"
            output_path = tmp_path / "dataset.jsonl"

            (repo_path / "features").mkdir(parents=True)
            (repo_path / "reports").mkdir(parents=True)

            feature_text = """Feature: Edit Project

  Scenario: Updating a project: success
    Given a project exists
    When I update the project
    Then the update is saved

  Scenario: Healthy scenario
    Given a project exists
    When I open the project
    Then the page loads
"""
            (repo_path / "features" / "edit_project.feature").write_text(
                feature_text,
                encoding="utf-8",
            )

            original_report = [
                {
                    "uri": "features/edit_project.feature",
                    "name": "Edit Project",
                    "elements": [
                        {
                            "type": "scenario",
                            "keyword": "Scenario",
                            "name": "Updating a project: success",
                            "line": 3,
                            "steps": [
                                {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                {"keyword": "When ", "name": "I update the project", "result": {"status": "passed"}},
                                {"keyword": "Then ", "name": "the update is saved", "result": {"status": "passed"}},
                            ],
                        },
                        {
                            "type": "scenario",
                            "keyword": "Scenario",
                            "name": "Healthy scenario",
                            "line": 8,
                            "steps": [
                                {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                {"keyword": "When ", "name": "I open the project", "result": {"status": "passed"}},
                                {"keyword": "Then ", "name": "the page loads", "result": {"status": "passed"}},
                            ],
                        },
                    ],
                }
            ]
            report_path = repo_path / "reports" / "report.json"
            report_path.write_text(json.dumps(original_report), encoding="utf-8")

            entries = gen.process_report(str(report_path), str(repo_path), "ruby")
            by_name = {entry["scenario_name"]: entry for entry in entries}

            for scenario_name, final_status in (
                ("Updating a project: success", "failed"),
                ("Healthy scenario", "passed"),
            ):
                entry = by_name[scenario_name]
                snapshot_feature_file = gen.canonical_feature_file_path(
                    entry["feature_file"],
                    None,
                    entry["repo_path"],
                )
                slug = gen._slugify(
                    entry["scenario_name"],
                    snapshot_feature_file,
                    entry["feature_content"],
                )
                snapshot_root = cache_dir / "snapshots" / entry["repository"] / slug
                snapshot_feature = snapshot_root / snapshot_feature_file
                snapshot_report = snapshot_root / "reports" / "report.json"
                snapshot_feature.parent.mkdir(parents=True, exist_ok=True)
                snapshot_report.parent.mkdir(parents=True, exist_ok=True)

                snapshot_feature.write_text(entry["feature_content"], encoding="utf-8")
                steps = [
                    {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                    {
                        "keyword": "When ",
                        "name": "the snapshot is executed",
                        "result": {"status": final_status},
                    },
                    {
                        "keyword": "Then ",
                        "name": "the outcome is recorded",
                        "result": {"status": "skipped" if final_status != "passed" else "passed"},
                    },
                ]
                snapshot_report.write_text(
                    json.dumps(
                        [
                            {
                                "uri": entry["feature_file"],
                                "name": "Edit Project",
                                "elements": [
                                    {
                                        "type": "background",
                                        "keyword": "Background",
                                        "name": "",
                                        "steps": [],
                                    },
                                    {
                                        "type": "scenario",
                                        "keyword": "Scenario",
                                        "name": entry["scenario_name"],
                                        "steps": steps,
                                    },
                                ],
                            }
                        ]
                    ),
                    encoding="utf-8",
                )
                os.utime(snapshot_feature, (1000, 1000))
                os.utime(snapshot_report, (2000, 2000))

            gen.generate_dataset(
                reports_data=[
                    {
                        "repository": "AgileVentures/WebsiteOne",
                        "normalized_repo_path": str(repo_path),
                        "language": "ruby",
                        "reports_path": ["reports/report.json"],
                    }
                ],
                commands_data=[
                    {
                        "repository": "AgileVentures/WebsiteOne",
                        "valid": True,
                        "commands": ["bundle exec cucumber"],
                    }
                ],
                output_path=str(output_path),
                status_filter="passed",
                repos_cache_dir=str(cache_dir),
                snapshot_report_mode="require",
            )

            lines = output_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)

            entry = json.loads(lines[0])
            self.assertEqual(entry["scenario_name"], "Healthy scenario")
            self.assertEqual(entry["repository"], "agileventures_websiteone")

    def test_generate_dataset_prefers_failed_snapshot_report_over_passed_original_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "thekiddos_faith"
            output_path = tmp_path / "dataset.jsonl"

            (repo_path / "features").mkdir(parents=True)
            (repo_path / "reports").mkdir(parents=True)

            (repo_path / "features" / "proposal.feature").write_text(
                """Feature: Edit Project

  Scenario: Updating a project: success
    Given a project exists
    When I update the project
    Then the update is saved

  Scenario: Healthy scenario
    Given a project exists
    When I open the project
    Then the page loads
""",
                encoding="utf-8",
            )

            report = [
                {
                    "uri": "features/proposal.feature",
                    "name": "Proposal",
                    "elements": [
                        {
                            "type": "scenario",
                            "keyword": "Scenario",
                            "name": "Updating a project: success",
                            "line": 3,
                            "steps": [
                                {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                {"keyword": "When ", "name": "I update the project", "result": {"status": "passed"}},
                                {"keyword": "Then ", "name": "the update is saved", "result": {"status": "passed"}},
                            ],
                        },
                        {
                            "type": "scenario",
                            "keyword": "Scenario",
                            "name": "Healthy scenario",
                            "line": 8,
                            "steps": [
                                {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                {"keyword": "When ", "name": "I open the project", "result": {"status": "passed"}},
                                {"keyword": "Then ", "name": "the page loads", "result": {"status": "passed"}},
                            ],
                        },
                    ],
                }
            ]
            report_path = repo_path / "reports" / "report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            entries = gen.process_report(str(report_path), str(repo_path), "ruby")
            entry = entries[0]

            snapshot_dir = tmp_path / "snapshot"
            (snapshot_dir / "features").mkdir(parents=True)
            (snapshot_dir / "reports").mkdir(parents=True)
            feature_path = snapshot_dir / "features" / "proposal.feature"
            feature_path.write_text(entry["feature_content"], encoding="utf-8")
            snapshot_report = snapshot_dir / "reports" / "report.json"
            snapshot_report.write_text(
                json.dumps(
                    [
                        {
                            "uri": "features/proposal.feature",
                            "name": "Proposal",
                            "elements": [
                                {
                                    "type": "scenario",
                                    "keyword": "Scenario",
                                    "name": "Updating a project: success",
                                    "steps": [
                                        {"keyword": "Given ", "name": "a project exists", "result": {"status": "passed"}},
                                        {"keyword": "When ", "name": "I update the project", "result": {"status": "failed"}},
                                        {"keyword": "Then ", "name": "the update is saved", "result": {"status": "skipped"}},
                                    ],
                                }
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            os.utime(feature_path, (1000, 1000))
            os.utime(snapshot_report, (2000, 2000))

            status = gen.snapshot_report_status(
                {
                    "feature_file": "features/proposal.feature",
                    "feature_content": entry["feature_content"],
                    "scenario_name": "Updating a project: success",
                    "_source_report_rel": "reports/report.json",
                },
                str(snapshot_dir),
            )

            self.assertEqual(status, "failed")


class SnapshotTests(unittest.TestCase):
    def test_create_snapshot_generates_single_step_definition_file_and_removes_originals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "features" / "common" / "helpers").mkdir(parents=True)
            (repo_path / "features" / "step_definitions").mkdir(parents=True)

            (repo_path / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )
            (repo_path / "features" / "common" / "background_steps.ts").write_text(
                "\n".join(
                    [
                        "import { Given } from '@cucumber/cucumber';",
                        "import { setup } from './helpers/setup';",
                        "",
                        "let counter = 0;",
                        "Given('background step', function () {",
                        "  setup();",
                        "  counter += 1;",
                        "});",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            (repo_path / "features" / "step_definitions" / "scenario_steps.ts").write_text(
                "\n".join(
                    [
                        "import { When, Then } from '@cucumber/cucumber';",
                        "",
                        "let counter = 0;",
                        "When('scenario step', function () {",
                        "  counter += 1;",
                        "});",
                        "",
                        "Then('I see success', function () {});",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            (repo_path / "features" / "common" / "helpers" / "setup.ts").write_text(
                "export function setup() {}\n",
                encoding="utf-8",
            )

            feature_content = """Feature: New

Scenario: fresh
  Given background step
  When scenario step
  Then I see success
"""
            slug = gen._slugify("fresh", "features/sample.feature", feature_content)
            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "nodejs",
                "feature_file": "features/sample.feature",
                "feature_content": feature_content,
                "scenario_name": "fresh",
                "step_definitions_files": [
                    {
                        "name": "background_steps.ts",
                        "path": "features/common/background_steps.ts",
                        "content": (repo_path / "features" / "common" / "background_steps.ts").read_text(
                            encoding="utf-8"
                        ),
                    },
                    {
                        "name": "scenario_steps.ts",
                        "path": "features/step_definitions/scenario_steps.ts",
                        "content": (repo_path / "features" / "step_definitions" / "scenario_steps.ts").read_text(
                            encoding="utf-8"
                        ),
                    },
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "background",
                        "step_keyword": "Given",
                        "step_text": "background step",
                        "match_location": "features/common/background_steps.ts:1",
                        "step_definition": {
                            "name": "background_steps.ts",
                            "path": "features/common/background_steps.ts",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "When",
                        "step_text": "scenario step",
                        "match_location": "features/step_definitions/scenario_steps.ts:1",
                        "step_definition": {
                            "name": "scenario_steps.ts",
                            "path": "features/step_definitions/scenario_steps.ts",
                        },
                    },
                    {
                        "step_order": 3,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "I see success",
                        "match_location": "features/step_definitions/scenario_steps.ts:1",
                        "step_definition": {
                            "name": "scenario_steps.ts",
                            "path": "features/step_definitions/scenario_steps.ts",
                        },
                    },
                ],
                "system_code_files": [
                    {
                        "name": "setup.ts",
                        "path": "features/common/helpers/setup.ts",
                        "content": "export function setup() {}\n",
                    }
                ],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_root = Path(snapshot_path)
            merged_step_file = entry["snapshot_step_definition_file"]

            self.assertIsNotNone(merged_step_file)
            self.assertEqual(
                merged_step_file["path"],
                f"features/step_definitions/{slug}_snapshot_steps.ts",
            )
            self.assertTrue((snapshot_root / merged_step_file["path"]).exists())
            self.assertFalse((snapshot_root / "features" / "common" / "background_steps.ts").exists())
            self.assertFalse(
                (snapshot_root / "features" / "step_definitions" / "scenario_steps.ts").exists()
            )
            self.assertIn("background step", merged_step_file["content"])
            self.assertIn("scenario step", merged_step_file["content"])
            self.assertIn("../common/helpers/setup", merged_step_file["content"])
            self.assertTrue(Path(entry["system_code_files"][0]["abs_path"]).exists())
            self.assertEqual(len(entry["step_definitions_files"]), 2)

    def test_create_snapshot_reuses_original_step_definition_when_background_and_scenario_share_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "features" / "step_definitions").mkdir(parents=True)
            (repo_path / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )
            shared_content = "\n".join(
                [
                    "import { Given, When, Then } from '@cucumber/cucumber';",
                    "",
                    "Given('background step', function () {});",
                    "When('scenario step', function () {});",
                    "Then('I see success', function () {});",
                    "",
                ]
            )
            (repo_path / "features" / "step_definitions" / "shared_steps.ts").write_text(
                shared_content,
                encoding="utf-8",
            )

            feature_content = """Feature: New

Background:
  Given background step

Scenario: fresh
  When scenario step
  Then I see success
"""
            slug = gen._slugify("fresh", "features/sample.feature", feature_content)
            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "nodejs",
                "feature_file": "features/sample.feature",
                "feature_content": feature_content,
                "scenario_name": "fresh",
                "step_definitions_files": [
                    {
                        "name": "shared_steps.ts",
                        "path": "features/step_definitions/shared_steps.ts",
                        "content": shared_content,
                    }
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "background",
                        "step_keyword": "Given",
                        "step_text": "background step",
                        "match_location": "features/step_definitions/shared_steps.ts:1",
                        "step_definition": {
                            "name": "shared_steps.ts",
                            "path": "features/step_definitions/shared_steps.ts",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "When",
                        "step_text": "scenario step",
                        "match_location": "features/step_definitions/shared_steps.ts:1",
                        "step_definition": {
                            "name": "shared_steps.ts",
                            "path": "features/step_definitions/shared_steps.ts",
                        },
                    },
                    {
                        "step_order": 3,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "I see success",
                        "match_location": "features/step_definitions/shared_steps.ts:1",
                        "step_definition": {
                            "name": "shared_steps.ts",
                            "path": "features/step_definitions/shared_steps.ts",
                        },
                    },
                ],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_root = Path(snapshot_path)
            snapshot_step_file = entry["snapshot_step_definition_file"]

            self.assertIsNotNone(snapshot_step_file)
            self.assertEqual(
                snapshot_step_file["path"],
                "features/step_definitions/shared_steps.ts",
            )
            self.assertTrue((snapshot_root / snapshot_step_file["path"]).exists())
            self.assertEqual(
                (snapshot_root / snapshot_step_file["path"]).read_text(encoding="utf-8"),
                shared_content,
            )
            self.assertFalse(
                (snapshot_root / f"features/step_definitions/{slug}_snapshot_steps.ts").exists()
            )

    def test_create_snapshot_reuses_original_step_definition_when_only_one_file_is_needed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "features" / "step_definitions").mkdir(parents=True)
            (repo_path / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )
            original_content = "\n".join(
                [
                    "import { Given, Then } from '@cucumber/cucumber';",
                    "",
                    "Given('scenario step', function () {});",
                    "Then('I see success', function () {});",
                    "",
                ]
            )
            (repo_path / "features" / "step_definitions" / "controller.steps.ts").write_text(
                original_content,
                encoding="utf-8",
            )

            feature_content = """Feature: New

Scenario: fresh
  Given scenario step
  Then I see success
"""
            slug = gen._slugify("fresh", "features/sample.feature", feature_content)
            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "nodejs",
                "feature_file": "features/sample.feature",
                "feature_content": feature_content,
                "scenario_name": "fresh",
                "step_definitions_files": [
                    {
                        "name": "controller.steps.ts",
                        "path": "features/step_definitions/controller.steps.ts",
                        "content": original_content,
                    }
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "scenario",
                        "step_keyword": "Given",
                        "step_text": "scenario step",
                        "match_location": "features/step_definitions/controller.steps.ts:1",
                        "step_definition": {
                            "name": "controller.steps.ts",
                            "path": "features/step_definitions/controller.steps.ts",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "I see success",
                        "match_location": "features/step_definitions/controller.steps.ts:1",
                        "step_definition": {
                            "name": "controller.steps.ts",
                            "path": "features/step_definitions/controller.steps.ts",
                        },
                    },
                ],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_root = Path(snapshot_path)
            snapshot_step_file = entry["snapshot_step_definition_file"]

            self.assertIsNotNone(snapshot_step_file)
            self.assertEqual(
                snapshot_step_file["path"],
                "features/step_definitions/controller.steps.ts",
            )
            self.assertTrue((snapshot_root / snapshot_step_file["path"]).exists())
            self.assertEqual(
                (snapshot_root / snapshot_step_file["path"]).read_text(encoding="utf-8"),
                original_content,
            )
            self.assertFalse(
                (snapshot_root / f"features/step_definitions/{slug}_snapshot_steps.ts").exists()
            )

    def test_create_snapshot_generates_ruby_merged_file_with_short_header_comment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "features" / "step_definitions").mkdir(parents=True)
            (repo_path / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )

            background_steps = "\n".join(
                [
                    "Given('the form is open') do",
                    "end",
                    "",
                ]
            )
            save_steps = "\n".join(
                [
                    "When('I remove focus from the form') do",
                    "end",
                    "",
                    "Then('the item is saved') do",
                    "end",
                    "",
                ]
            )

            (repo_path / "features" / "step_definitions" / "background_steps.rb").write_text(
                background_steps,
                encoding="utf-8",
            )
            (repo_path / "features" / "step_definitions" / "save_steps.rb").write_text(
                save_steps,
                encoding="utf-8",
            )

            feature_content = """Feature: Save item

Scenario: Removing focus from the form saves the item
  Given the form is open
  When I remove focus from the form
  Then the item is saved
"""
            slug = gen._slugify("Removing focus from the form saves the item", "features/sample.feature", feature_content)
            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "ruby",
                "feature_file": "features/sample.feature",
                "feature_content": feature_content,
                "scenario_name": "Removing focus from the form saves the item",
                "step_definitions_files": [
                    {
                        "name": "background_steps.rb",
                        "path": "features/step_definitions/background_steps.rb",
                        "content": background_steps,
                    },
                    {
                        "name": "save_steps.rb",
                        "path": "features/step_definitions/save_steps.rb",
                        "content": save_steps,
                    },
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "scenario",
                        "step_keyword": "Given",
                        "step_text": "the form is open",
                        "match_location": "features/step_definitions/background_steps.rb:1",
                        "step_definition": {
                            "name": "background_steps.rb",
                            "path": "features/step_definitions/background_steps.rb",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "When",
                        "step_text": "I remove focus from the form",
                        "match_location": "features/step_definitions/save_steps.rb:1",
                        "step_definition": {
                            "name": "save_steps.rb",
                            "path": "features/step_definitions/save_steps.rb",
                        },
                    },
                    {
                        "step_order": 3,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "the item is saved",
                        "match_location": "features/step_definitions/save_steps.rb:4",
                        "step_definition": {
                            "name": "save_steps.rb",
                            "path": "features/step_definitions/save_steps.rb",
                        },
                    },
                ],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_step_file = entry["snapshot_step_definition_file"]
            self.assertIsNotNone(snapshot_step_file)
            self.assertEqual(
                snapshot_step_file["path"],
                f"features/step_definitions/{slug}_snapshot_steps.rb",
            )
            self.assertEqual(snapshot_step_file["content"].splitlines()[0], "# Snapshot step definitions")
            self.assertTrue(
                all(len(line) <= 80 for line in snapshot_step_file["content"].splitlines() if line.startswith("#"))
            )

    def test_create_snapshot_merges_java_snapshot_steps_into_single_public_class(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "src" / "test" / "java" / "steps").mkdir(parents=True)
            (repo_path / "src" / "test" / "resources" / "features").mkdir(parents=True)
            (repo_path / "src" / "test" / "resources" / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )

            login_steps = "\n".join(
                [
                    "package steps;",
                    "",
                    "import io.cucumber.java.en.Given;",
                    "import io.cucumber.java.en.When;",
                    "import io.cucumber.spring.CucumberContextConfiguration;",
                    "import org.springframework.beans.factory.annotation.Autowired;",
                    "",
                    "@CucumberContextConfiguration",
                    "class LoginSteps {",
                    "    @Autowired",
                    "    private LoginPage loginPage;",
                    "",
                    '    @Given("I open the login page")',
                    "    public void iOpenTheLoginPage() {",
                    "        navigate();",
                    "    }",
                    "",
                    '    @When("I submit invalid credentials")',
                    "    public void iSubmitInvalidCredentials() {",
                    "        loginPage.submit();",
                    "    }",
                    "",
                    "    private void navigate() {",
                    "        loginPage.open();",
                    "    }",
                    "}",
                    "",
                ]
            )
            status_steps = "\n".join(
                [
                    "package steps;",
                    "",
                    "import io.cucumber.java.Before;",
                    "import io.cucumber.java.en.Then;",
                    "import org.springframework.beans.factory.annotation.Autowired;",
                    "",
                    "public class StatusSteps {",
                    "    @Autowired",
                    "    private LoginPage loginPage;",
                    "",
                    "    @Before",
                    "    public void resetState() {",
                    "        loginPage.reset();",
                    "    }",
                    "",
                    '    @Then("I see an error message")',
                    "    public void iSeeAnErrorMessage() {",
                    "        loginPage.assertError();",
                    "    }",
                    "}",
                    "",
                ]
            )

            (repo_path / "src" / "test" / "java" / "steps" / "LoginSteps.java").write_text(
                login_steps,
                encoding="utf-8",
            )
            (repo_path / "src" / "test" / "java" / "steps" / "StatusSteps.java").write_text(
                status_steps,
                encoding="utf-8",
            )

            feature_content = """Feature: Login

Scenario: fresh
  Given I open the login page
  Then I see an error message
"""
            feature_path = "src/test/resources/features/sample.feature"
            slug = gen._slugify("fresh", feature_path, feature_content)
            class_name = gen._snapshot_step_definition_class_name(slug)
            given_line = next(
                index
                for index, line in enumerate(login_steps.splitlines(), start=1)
                if '@Given("I open the login page")' in line
            )
            then_line = next(
                index
                for index, line in enumerate(status_steps.splitlines(), start=1)
                if '@Then("I see an error message")' in line
            )

            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "java",
                "feature_file": feature_path,
                "feature_content": feature_content,
                "scenario_name": "fresh",
                "step_definitions_files": [
                    {
                        "name": "LoginSteps.java",
                        "path": "src/test/java/steps/LoginSteps.java",
                        "content": login_steps,
                    },
                    {
                        "name": "StatusSteps.java",
                        "path": "src/test/java/steps/StatusSteps.java",
                        "content": status_steps,
                    },
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "scenario",
                        "step_keyword": "Given",
                        "step_text": "I open the login page",
                        "match_location": f"src/test/java/steps/LoginSteps.java:{given_line}",
                        "step_definition": {
                            "name": "LoginSteps.java",
                            "path": "src/test/java/steps/LoginSteps.java",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "I see an error message",
                        "match_location": f"src/test/java/steps/StatusSteps.java:{then_line}",
                        "step_definition": {
                            "name": "StatusSteps.java",
                            "path": "src/test/java/steps/StatusSteps.java",
                        },
                    },
                ],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_step_file = entry["snapshot_step_definition_file"]
            self.assertIsNotNone(snapshot_step_file)
            self.assertEqual(
                snapshot_step_file["path"],
                f"src/test/java/steps/{class_name}.java",
            )
            self.assertTrue((Path(snapshot_path) / snapshot_step_file["path"]).exists())

            merged_content = snapshot_step_file["content"]
            self.assertIn(f"public class {class_name}", merged_content)
            self.assertEqual(merged_content.count("public class "), 1)
            self.assertNotIn("class LoginSteps", merged_content)
            self.assertNotIn("class StatusSteps", merged_content)
            self.assertEqual(merged_content.count("private LoginPage loginPage;"), 1)
            self.assertIn("@CucumberContextConfiguration", merged_content)
            self.assertIn("@Before", merged_content)
            self.assertIn('@Given("I open the login page")', merged_content)
            self.assertIn('@Then("I see an error message")', merged_content)
            self.assertIn("private void navigate()", merged_content)
            self.assertNotIn('@When("I submit invalid credentials")', merged_content)

    def test_create_snapshot_resolves_conflicting_java_imports_by_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / "src" / "test" / "java" / "cucumber" / "stepDefinitions").mkdir(parents=True)
            (repo_path / "src" / "test" / "resources" / "features").mkdir(parents=True)
            (repo_path / "src" / "test" / "resources" / "features" / "cards.feature").write_text(
                "Feature: Cards\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )

            user_steps = "\n".join(
                [
                    "package cucumber.stepDefinitions;",
                    "",
                    "import io.cucumber.java.en.Given;",
                    "import java.text.ParseException;",
                    "",
                    "public class UserSteps {",
                    '    @Given("a user exists")',
                    "    public void aUserExists() {",
                    "    }",
                    "}",
                    "",
                ]
            )
            card_steps = "\n".join(
                [
                    "package cucumber.stepDefinitions;",
                    "",
                    "import io.cucumber.java.en.Then;",
                    "import net.minidev.json.parser.ParseException;",
                    "",
                    "public class CardSteps {",
                    '    @Then("the user is created")',
                    "    public void theUserIsCreated() throws ParseException {",
                    "    }",
                    "}",
                    "",
                ]
            )

            (repo_path / "src" / "test" / "java" / "cucumber" / "stepDefinitions" / "UserSteps.java").write_text(
                user_steps,
                encoding="utf-8",
            )
            (repo_path / "src" / "test" / "java" / "cucumber" / "stepDefinitions" / "CardSteps.java").write_text(
                card_steps,
                encoding="utf-8",
            )

            feature_content = """Feature: Cards

Scenario: create
  Given a user exists
  Then the user is created
"""
            feature_path = "src/test/resources/features/cards.feature"
            slug = gen._slugify("create", feature_path, feature_content)
            class_name = gen._snapshot_step_definition_class_name(slug)
            given_line = next(
                index
                for index, line in enumerate(user_steps.splitlines(), start=1)
                if '@Given("a user exists")' in line
            )
            then_line = next(
                index
                for index, line in enumerate(card_steps.splitlines(), start=1)
                if '@Then("the user is created")' in line
            )

            entry = {
                "repository": "demo_repo",
                "repo_path": str(repo_path),
                "language": "java",
                "feature_file": feature_path,
                "feature_content": feature_content,
                "scenario_name": "create",
                "step_definitions_files": [
                    {
                        "name": "UserSteps.java",
                        "path": "src/test/java/cucumber/stepDefinitions/UserSteps.java",
                        "content": user_steps,
                    },
                    {
                        "name": "CardSteps.java",
                        "path": "src/test/java/cucumber/stepDefinitions/CardSteps.java",
                        "content": card_steps,
                    },
                ],
                "step_definition_matches": [
                    {
                        "step_order": 1,
                        "step_source": "scenario",
                        "step_keyword": "Given",
                        "step_text": "a user exists",
                        "match_location": (
                            "src/test/java/cucumber/stepDefinitions/UserSteps.java:"
                            f"{given_line}"
                        ),
                        "step_definition": {
                            "name": "UserSteps.java",
                            "path": "src/test/java/cucumber/stepDefinitions/UserSteps.java",
                        },
                    },
                    {
                        "step_order": 2,
                        "step_source": "scenario",
                        "step_keyword": "Then",
                        "step_text": "the user is created",
                        "match_location": (
                            "src/test/java/cucumber/stepDefinitions/CardSteps.java:"
                            f"{then_line}"
                        ),
                        "step_definition": {
                            "name": "CardSteps.java",
                            "path": "src/test/java/cucumber/stepDefinitions/CardSteps.java",
                        },
                    },
                ],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_step_file = entry["snapshot_step_definition_file"]
            self.assertIsNotNone(snapshot_step_file)
            self.assertEqual(
                snapshot_step_file["path"],
                f"src/test/java/cucumber/stepDefinitions/{class_name}.java",
            )

            merged_content = snapshot_step_file["content"]
            self.assertIn("import net.minidev.json.parser.ParseException;", merged_content)
            self.assertNotIn("import java.text.ParseException;", merged_content)
            self.assertIn("public void theUserIsCreated() throws ParseException", merged_content)

    def test_prunes_node_modules_from_cached_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src_repo = tmp_path / "source-repo"
            cache_dir = tmp_path / "cache"
            cached_repo = cache_dir / "original" / src_repo.name

            (src_repo / "src").mkdir(parents=True)
            (src_repo / "src" / "index.js").write_text("console.log('ok');\n", encoding="utf-8")

            (cached_repo / "node_modules" / "pkg").mkdir(parents=True)
            (cached_repo / "node_modules" / "pkg" / "index.js").write_text(
                "module.exports = {};\n",
                encoding="utf-8",
            )

            path_map = gen.copy_repos_to_cache(
                [{"normalized_repo_path": str(src_repo)}],
                str(cache_dir),
            )

            self.assertEqual(path_map[str(src_repo)], str(cached_repo))
            self.assertFalse((cached_repo / "node_modules").exists())

    def test_preserves_git_for_alkiln_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / ".git").mkdir(parents=True)
            (repo_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
            (repo_path / "features").mkdir(parents=True)
            (repo_path / "features" / "sample.feature").write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )
            (repo_path / "lib").mkdir(parents=True)
            (repo_path / "lib" / "steps.js").write_text("module.exports = {};\n", encoding="utf-8")
            (repo_path / "node_modules" / "demo-pkg").mkdir(parents=True)
            (repo_path / "node_modules" / "demo-pkg" / "index.js").write_text(
                "module.exports = 'demo';\n",
                encoding="utf-8",
            )

            entry = {
                "repository": "suffolklitlab_alkiln",
                "repo_path": str(repo_path),
                "feature_file": "features/sample.feature",
                "feature_content": "Feature: New\n\nScenario: fresh\n  Given new\n",
                "scenario_name": "fresh",
                "step_definitions_files": [{"path": "lib/steps.js", "content": "module.exports = {};\n"}],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_root = Path(snapshot_path)
            self.assertTrue((snapshot_root / ".git" / "config").exists())
            self.assertEqual(
                entry["snapshot_step_definition_file"]["path"],
                "lib/steps.js",
            )
            self.assertTrue(
                (snapshot_root / entry["snapshot_step_definition_file"]["path"]).exists()
            )
            self.assertEqual(
                (snapshot_root / "features" / "sample.feature").read_text(encoding="utf-8"),
                "Feature: New\n\nScenario: fresh\n  Given new\n",
            )
            self.assertFalse((snapshot_root / "node_modules").exists())

    def test_preserves_git_for_arc_e_tect_phonebook_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_path = tmp_path / "repo"
            cache_dir = tmp_path / "cache"

            (repo_path / ".git").mkdir(parents=True)
            (repo_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
            (
                repo_path
                / "src"
                / "bdd-test"
                / "resources"
                / "com"
                / "arc_e_tect"
                / "blog"
                / "phonebook"
                / "web"
                / "contacts"
            ).mkdir(parents=True)
            (
                repo_path
                / "src"
                / "bdd-test"
                / "resources"
                / "com"
                / "arc_e_tect"
                / "blog"
                / "phonebook"
                / "web"
                / "contacts"
                / "add_a_contact.feature"
            ).write_text(
                "Feature: Old\n\nScenario: old\n  Given old\n",
                encoding="utf-8",
            )

            entry = {
                "repository": "arc-e-tect_arc-e-tect_phonebook",
                "repo_path": str(repo_path),
                "feature_file": (
                    "src/bdd-test/resources/com/arc_e_tect/blog/phonebook/web/contacts/"
                    "add_a_contact.feature"
                ),
                "feature_content": "Feature: New\n\nScenario: fresh\n  Given new\n",
                "scenario_name": "fresh",
                "step_definitions_files": [],
                "system_code_files": [],
            }

            snapshot_path = gen.create_snapshot(entry, str(cache_dir))

            self.assertIsNotNone(snapshot_path)
            snapshot_root = Path(snapshot_path)
            self.assertTrue((snapshot_root / ".git" / "config").exists())


if __name__ == "__main__":
    unittest.main()
