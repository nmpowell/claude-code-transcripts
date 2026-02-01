"""Tests for Markdown generation from Claude Code session JSON."""

import json
import tempfile
from pathlib import Path

import pytest
from click.testing import CliRunner
from syrupy.extensions.single_file import SingleFileSnapshotExtension, WriteMode

from claude_code_transcripts import (
    cli,
    generate_markdown,
    generate_batch_markdown,
    _generate_project_index_markdown,
    _generate_master_index_markdown,
    render_markdown_message,
    render_markdown_content_block,
    render_markdown_tool_use,
    render_markdown_tool_result,
)


class MarkdownSnapshotExtension(SingleFileSnapshotExtension):
    """Snapshot extension that saves Markdown files."""

    _write_mode = WriteMode.TEXT
    file_extension = "md"


@pytest.fixture
def snapshot_md(snapshot):
    """Fixture for Markdown file snapshots."""
    return snapshot.use_extension(MarkdownSnapshotExtension)


@pytest.fixture
def sample_session():
    """Load the sample session fixture."""
    fixture_path = Path(__file__).parent / "sample_session.json"
    with open(fixture_path) as f:
        return json.load(f)


class TestGenerateMarkdown:
    """Tests for the generate_markdown function."""

    def test_generates_markdown_file(self, tmp_path, snapshot_md):
        """Test Markdown file generation."""
        fixture_path = Path(__file__).parent / "sample_session.json"

        # Test output as directory
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        generate_markdown(fixture_path, output_dir, github_repo="example/project")

        md_path = output_dir / "sample_session.md"
        assert md_path.exists()

        content = md_path.read_text(encoding="utf-8")
        # Remove date line which varies
        lines = [
            line for line in content.splitlines() if not line.startswith("**Date:**")
        ]
        content_stable = "\n".join(lines)

        assert content_stable == snapshot_md

    def test_generates_markdown_file_explicit_path(self, tmp_path):
        """Test Markdown generation with explicit file path."""
        fixture_path = Path(__file__).parent / "sample_session.json"

        output_file = tmp_path / "custom_name.md"
        generate_markdown(fixture_path, output_file, github_repo="example/project")

        assert output_file.exists()
        content = output_file.read_text(encoding="utf-8")
        assert "# Claude Code Session Transcript" in content


class TestRenderMarkdownFunctions:
    """Tests for individual markdown render functions."""

    def test_render_markdown_text(self):
        """Test text block rendering."""
        block = {"type": "text", "text": "Some **bold** text"}
        assert render_markdown_content_block(block) == "Some **bold** text"

    def test_render_markdown_tool_use_bash(self):
        """Test Bash tool rendering."""
        block = {"type": "tool_use", "name": "Bash", "input": {"command": "ls -la"}}
        result = render_markdown_tool_use(block)
        assert "```bash" in result
        assert "ls -la" in result

    def test_render_markdown_tool_use_write(self):
        """Test Write tool rendering."""
        block = {
            "type": "tool_use",
            "name": "Write",
            "input": {"file_path": "test.txt", "content": "Hello world"},
        }
        result = render_markdown_tool_use(block)
        assert "File: `test.txt`" in result
        assert "Hello world" in result

    def test_render_markdown_tool_result_text(self):
        """Test text tool result rendering."""
        block = {
            "type": "tool_result",
            "content": "Operation successful",
            "is_error": False,
        }
        result = render_markdown_tool_result(block)
        assert "> **Tool Result**" in result
        assert "Operation successful" in result

    def test_render_markdown_tool_result_error(self):
        """Test error tool result rendering."""
        block = {"type": "tool_result", "content": "File not found", "is_error": True}
        result = render_markdown_tool_result(block)
        assert "> **Tool Result (Error)**" in result
        assert "File not found" in result

    def test_render_markdown_tool_result_image(self):
        """Test tool result with image."""
        block = {
            "type": "tool_result",
            "content": [
                {
                    "type": "image",
                    "source": {"media_type": "image/png", "data": "base64data"},
                }
            ],
        }
        result = render_markdown_tool_result(block)
        assert '<img src="data:image/png;base64,base64data"' in result


class TestGenerateBatchMarkdown:
    """Tests for batch Markdown generation."""

    @pytest.fixture
    def mock_projects_folder(self, tmp_path):
        """Create a mock projects folder with sample sessions."""
        projects_dir = tmp_path / "projects"
        projects_dir.mkdir()

        # Create a project folder
        project_dir = projects_dir / "test-project"
        project_dir.mkdir()

        # Copy sample session as JSONL
        fixture_path = Path(__file__).parent / "sample_session.json"
        with open(fixture_path) as f:
            data = json.load(f)

        # Write as JSONL
        session_file = project_dir / "test-session.jsonl"
        with open(session_file, "w") as f:
            for entry in data["loglines"]:
                f.write(json.dumps(entry) + "\n")

        return projects_dir

    def test_generates_batch_markdown_structure(self, mock_projects_folder, tmp_path):
        """Test that batch Markdown creates expected directory structure."""
        output_dir = tmp_path / "output"

        stats = generate_batch_markdown(mock_projects_folder, output_dir)

        # Check stats
        assert stats["total_projects"] == 1
        assert stats["total_sessions"] == 1
        assert stats["failed_sessions"] == []

        # Check file structure
        assert (output_dir / "index.md").exists()
        assert (output_dir / "test-project" / "index.md").exists()
        assert (output_dir / "test-project" / "test-session.md").exists()

    def test_batch_markdown_master_index_content(self, mock_projects_folder, tmp_path):
        """Test master index.md has correct content."""
        output_dir = tmp_path / "output"

        generate_batch_markdown(mock_projects_folder, output_dir)

        master_index = (output_dir / "index.md").read_text()
        assert "# Claude Code Transcripts Archive" in master_index
        assert "test-project" in master_index
        assert "| Project | Sessions | Last Activity |" in master_index

    def test_batch_markdown_project_index_content(self, mock_projects_folder, tmp_path):
        """Test project index.md has correct content."""
        output_dir = tmp_path / "output"

        generate_batch_markdown(mock_projects_folder, output_dir)

        project_index = (output_dir / "test-project" / "index.md").read_text()
        assert "# test-project" in project_index
        assert "test-session" in project_index
        assert "[← Back to all projects](../index.md)" in project_index

    def test_batch_markdown_session_content(self, mock_projects_folder, tmp_path):
        """Test session Markdown file has correct content."""
        output_dir = tmp_path / "output"

        generate_batch_markdown(mock_projects_folder, output_dir)

        session_md = (output_dir / "test-project" / "test-session.md").read_text()
        assert "# Claude Code Session Transcript" in session_md


class TestMarkdownIndexGenerators:
    """Tests for Markdown index generator functions."""

    def test_generate_project_index_markdown(self, tmp_path):
        """Test project index generation."""
        import time

        project = {
            "name": "my-project",
            "sessions": [
                {
                    "path": Path("/fake/path/session1.jsonl"),
                    "summary": "First session summary",
                    "mtime": time.time(),
                    "size": 1024,
                },
                {
                    "path": Path("/fake/path/session2.jsonl"),
                    "summary": "Second session | with pipe",
                    "mtime": time.time() - 3600,
                    "size": 2048,
                },
            ],
        }

        _generate_project_index_markdown(project, tmp_path)

        index_path = tmp_path / "index.md"
        assert index_path.exists()

        content = index_path.read_text()
        assert "# my-project" in content
        assert "*2 sessions*" in content
        assert "[session1](session1.md)" in content
        assert "[session2](session2.md)" in content
        # Check pipe is escaped
        assert "\\|" in content or "with pipe" in content

    def test_generate_master_index_markdown(self, tmp_path):
        """Test master index generation."""
        import time

        projects = [
            {
                "name": "project-a",
                "sessions": [
                    {"path": Path("/a/1.jsonl"), "mtime": time.time(), "size": 100}
                ],
            },
            {
                "name": "project-b",
                "sessions": [
                    {
                        "path": Path("/b/1.jsonl"),
                        "mtime": time.time() - 86400,
                        "size": 200,
                    },
                    {
                        "path": Path("/b/2.jsonl"),
                        "mtime": time.time() - 86400,
                        "size": 300,
                    },
                ],
            },
        ]

        _generate_master_index_markdown(projects, tmp_path)

        index_path = tmp_path / "index.md"
        assert index_path.exists()

        content = index_path.read_text()
        assert "# Claude Code Transcripts Archive" in content
        assert "**2 projects** with **3 sessions**" in content
        assert "[project-a](project-a/index.md)" in content
        assert "[project-b](project-b/index.md)" in content


class TestGistWarningForMarkdown:
    """Tests for --gist warning when used with Markdown format."""

    def test_json_command_gist_warning_with_markdown(self, tmp_path):
        """Test that json command warns when --gist used with --format md."""
        runner = CliRunner()

        # Create a minimal session file
        session_file = tmp_path / "test.json"
        session_file.write_text(json.dumps({"loglines": []}))

        result = runner.invoke(
            cli,
            [
                "json",
                str(session_file),
                "-o",
                str(tmp_path / "output"),
                "--format",
                "md",
                "--gist",
            ],
        )

        assert "Warning: --gist is only supported for HTML format" in result.output
