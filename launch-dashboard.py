#!/usr/bin/env python3
"""
Launch swarm dashboard for agent-architect.

This utility script creates the swarm configuration, starts the dashboard
server in the background, and returns the dashboard URL.

Usage:
    from launch_dashboard import launch_dashboard

    url = launch_dashboard(
        swarm_name="my-project",
        swarm_dir="/workspace/my-project",
        agents={
            "agent-1-core": {"role": "Core Architect", "wave": 1, "mission": "..."},
            "agent-2-backend": {"role": "Backend Engineer", "wave": 2, "mission": "..."},
        },
        port=8080
    )
    print(f"Dashboard: {url}")

Or from command line:
    python launch-dashboard.py --name "my-project" --dir "/workspace/my-project" --port 8080
"""

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Any


# Default configuration
DEFAULT_PORT = 8080
PORT_RANGE_START = 8081
PORT_RANGE_END = 8089
FALLBACK_RANGE_START = 8090
FALLBACK_RANGE_END = 9000


def is_port_available(port: int) -> bool:
    """
    Check if a port is available for binding.

    Args:
        port: Port number to check

    Returns:
        True if port is available, False otherwise
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False


def select_port(preferred: int = DEFAULT_PORT) -> int:
    """
    Select an available port for the dashboard.

    Priority:
    1. Preferred port (default 8080)
    2. Alternative ports 8081-8089
    3. Random available port in range 8090-9000

    Args:
        preferred: Preferred port number

    Returns:
        Available port number

    Raises:
        RuntimeError: If no port is available
    """
    # Try preferred port first
    if is_port_available(preferred):
        return preferred

    # Try alternative ports
    for port in range(PORT_RANGE_START, PORT_RANGE_END + 1):
        if is_port_available(port):
            return port

    # Fallback to random port
    for port in range(FALLBACK_RANGE_START, FALLBACK_RANGE_END):
        if is_port_available(port):
            return port

    raise RuntimeError("No available ports for dashboard")


def create_swarm_config(
    swarm_name: str,
    swarm_dir: str,
    agents: Dict[str, Dict[str, Any]],
    port: int
) -> str:
    """
    Create the swarm-config.json file.

    Args:
        swarm_name: Name of the swarm/project
        swarm_dir: Base directory for the swarm
        agents: Dictionary of agent configurations
        port: Dashboard port number

    Returns:
        Path to the created config file
    """
    config = {
        "swarm_name": swarm_name,
        "start_time": datetime.utcnow().isoformat() + "Z",
        "swarm_dir": swarm_dir,
        "task_dir": swarm_dir,
        "dashboard": {
            "port": port,
            "refresh_interval": 5000,
            "auto_open_browser": False
        },
        "agents": {}
    }

    # Process each agent
    for agent_id, agent_data in agents.items():
        config["agents"][agent_id] = {
            "role": agent_data.get("role", agent_id),
            "wave": agent_data.get("wave", 1),
            "task_id": agent_data.get("task_id"),  # None until launched
            "mission": agent_data.get("mission", ""),
            "status": agent_data.get("status", "pending"),
            "progress": agent_data.get("progress", 0),
            "files_created": agent_data.get("files_created", []),
            "started_at": None,
            "completed_at": None
        }

    # Write config file
    config_path = os.path.join(swarm_dir, "swarm-config.json")
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)

    return config_path


def create_dashboard_server(swarm_dir: str) -> str:
    """
    Create the dashboard server script.

    Args:
        swarm_dir: Base directory for the swarm

    Returns:
        Path to the server script
    """
    server_code = '''#!/usr/bin/env python3
"""Simple HTTP server for swarm dashboard."""

import http.server
import json
import os
import socketserver
import sys
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
SWARM_DIR = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()

class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    """Custom handler for dashboard requests."""

    def __init__(self, *args, **kwargs):
        # Serve from dashboard directory if it exists
        dashboard_dir = os.path.join(SWARM_DIR, "dashboard")
        if os.path.exists(dashboard_dir):
            super().__init__(*args, directory=dashboard_dir, **kwargs)
        else:
            super().__init__(*args, directory=SWARM_DIR, **kwargs)

    def do_GET(self):
        """Handle GET requests."""
        if self.path == '/api/swarm-config':
            self.send_swarm_config()
        elif self.path == '/api/agent-status':
            self.send_agent_status()
        elif self.path == '/' or self.path == '/index.html':
            self.send_dashboard_html()
        else:
            super().do_GET()

    def send_swarm_config(self):
        """Send swarm configuration as JSON."""
        config_path = os.path.join(SWARM_DIR, "swarm-config.json")
        try:
            with open(config_path) as f:
                config = json.load(f)
            self.send_json_response(config)
        except FileNotFoundError:
            self.send_json_response({"error": "Config not found"}, 404)

    def send_agent_status(self):
        """Send aggregated agent status."""
        config_path = os.path.join(SWARM_DIR, "swarm-config.json")
        try:
            with open(config_path) as f:
                config = json.load(f)

            # Merge with individual agent status files
            for agent_id in config.get("agents", {}):
                status_path = os.path.join(SWARM_DIR, agent_id, "status.json")
                if os.path.exists(status_path):
                    try:
                        with open(status_path) as sf:
                            agent_status = json.load(sf)
                        config["agents"][agent_id].update({
                            "status": agent_status.get("status", "pending"),
                            "files_created": agent_status.get("files_created", []),
                            "progress": self._calculate_progress(agent_status)
                        })
                    except (json.JSONDecodeError, IOError):
                        pass

            self.send_json_response(config)
        except FileNotFoundError:
            self.send_json_response({"error": "Config not found"}, 404)

    def _calculate_progress(self, status):
        """Calculate progress percentage from status."""
        if status.get("status") == "completed":
            return 100
        elif status.get("status") == "in_progress":
            return status.get("progress", 50)
        elif status.get("status") == "failed":
            return 0
        return 0

    def send_dashboard_html(self):
        """Send the dashboard HTML page."""
        html = self._get_dashboard_html()
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.send_header("Content-Length", len(html))
        self.end_headers()
        self.wfile.write(html.encode())

    def send_json_response(self, data, status=200):
        """Send JSON response."""
        response = json.dumps(data, indent=2)
        self.send_response(status)
        self.send_header("Content-type", "application/json")
        self.send_header("Content-Length", len(response))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(response.encode())

    def _get_dashboard_html(self):
        """Generate dashboard HTML."""
        return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Swarm Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            color: #e8e8e8;
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1200px; margin: 0 auto; }
        header {
            text-align: center;
            padding: 30px 0;
            border-bottom: 1px solid #333;
            margin-bottom: 30px;
        }
        h1 { font-size: 2.5em; color: #00d4ff; margin-bottom: 10px; }
        .subtitle { color: #888; font-size: 1.1em; }
        .stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        .stat-card {
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 20px;
            text-align: center;
            border: 1px solid #333;
        }
        .stat-value { font-size: 2.5em; font-weight: bold; color: #00d4ff; }
        .stat-label { color: #888; margin-top: 5px; }
        .agents-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
        }
        .agent-card {
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 20px;
            border: 1px solid #333;
            transition: transform 0.2s, box-shadow 0.2s;
        }
        .agent-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 40px rgba(0,212,255,0.1);
        }
        .agent-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }
        .agent-name { font-size: 1.2em; font-weight: bold; }
        .agent-wave {
            background: #333;
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 0.8em;
        }
        .agent-role { color: #00d4ff; margin-bottom: 10px; }
        .agent-mission { color: #888; font-size: 0.9em; margin-bottom: 15px; }
        .progress-bar {
            background: #333;
            border-radius: 10px;
            height: 8px;
            overflow: hidden;
            margin-bottom: 10px;
        }
        .progress-fill {
            height: 100%;
            border-radius: 10px;
            transition: width 0.5s ease;
        }
        .status-pending .progress-fill { background: #666; width: 0%; }
        .status-in_progress .progress-fill { background: #00d4ff; }
        .status-completed .progress-fill { background: #00ff88; width: 100%; }
        .status-failed .progress-fill { background: #ff4444; }
        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.85em;
            text-transform: uppercase;
        }
        .status-pending { background: rgba(102,102,102,0.3); color: #888; }
        .status-in_progress { background: rgba(0,212,255,0.2); color: #00d4ff; }
        .status-completed { background: rgba(0,255,136,0.2); color: #00ff88; }
        .status-failed { background: rgba(255,68,68,0.2); color: #ff4444; }
        .files-list {
            margin-top: 10px;
            font-size: 0.85em;
            color: #666;
        }
        .files-list span { color: #00d4ff; }
        .error { color: #ff4444; text-align: center; padding: 50px; }
        .loading { text-align: center; padding: 50px; color: #888; }
        footer {
            text-align: center;
            padding: 30px;
            color: #666;
            border-top: 1px solid #333;
            margin-top: 30px;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>Swarm Dashboard</h1>
            <p class="subtitle" id="swarm-name">Loading...</p>
        </header>

        <div class="stats" id="stats">
            <div class="stat-card">
                <div class="stat-value" id="total-agents">-</div>
                <div class="stat-label">Total Agents</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="completed-agents">-</div>
                <div class="stat-label">Completed</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="in-progress-agents">-</div>
                <div class="stat-label">In Progress</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="overall-progress">-</div>
                <div class="stat-label">Overall Progress</div>
            </div>
        </div>

        <div class="agents-grid" id="agents-grid">
            <div class="loading">Loading agent data...</div>
        </div>

        <footer>
            <p>Auto-refreshing every 5 seconds | Swarm Dashboard v1.0</p>
        </footer>
    </div>

    <script>
        async function fetchData() {
            try {
                const response = await fetch('/api/agent-status');
                if (!response.ok) throw new Error('Failed to fetch');
                return await response.json();
            } catch (error) {
                console.error('Error fetching data:', error);
                return null;
            }
        }

        function renderDashboard(data) {
            if (!data || data.error) {
                document.getElementById('agents-grid').innerHTML =
                    '<div class="error">Error loading swarm data</div>';
                return;
            }

            // Update header
            document.getElementById('swarm-name').textContent = data.swarm_name || 'Unknown Swarm';

            // Calculate stats
            const agents = Object.entries(data.agents || {});
            const total = agents.length;
            const completed = agents.filter(([,a]) => a.status === 'completed').length;
            const inProgress = agents.filter(([,a]) => a.status === 'in_progress').length;
            const overallProgress = total > 0 ? Math.round((completed / total) * 100) : 0;

            // Update stats
            document.getElementById('total-agents').textContent = total;
            document.getElementById('completed-agents').textContent = completed;
            document.getElementById('in-progress-agents').textContent = inProgress;
            document.getElementById('overall-progress').textContent = overallProgress + '%';

            // Render agent cards
            const grid = document.getElementById('agents-grid');
            if (agents.length === 0) {
                grid.innerHTML = '<div class="loading">No agents registered</div>';
                return;
            }

            // Sort by wave
            agents.sort((a, b) => (a[1].wave || 1) - (b[1].wave || 1));

            grid.innerHTML = agents.map(([id, agent]) => {
                const progress = agent.progress || (agent.status === 'completed' ? 100 : 0);
                const filesCount = (agent.files_created || []).length;

                return `
                    <div class="agent-card status-${agent.status || 'pending'}">
                        <div class="agent-header">
                            <span class="agent-name">${id}</span>
                            <span class="agent-wave">Wave ${agent.wave || 1}</span>
                        </div>
                        <div class="agent-role">${agent.role || 'Unknown Role'}</div>
                        <div class="agent-mission">${agent.mission || 'No mission specified'}</div>
                        <div class="progress-bar">
                            <div class="progress-fill" style="width: ${progress}%"></div>
                        </div>
                        <span class="status-badge status-${agent.status || 'pending'}">
                            ${agent.status || 'pending'}
                        </span>
                        <div class="files-list">
                            Files created: <span>${filesCount}</span>
                        </div>
                    </div>
                `;
            }).join('');
        }

        async function update() {
            const data = await fetchData();
            renderDashboard(data);
        }

        // Initial load
        update();

        // Auto-refresh every 5 seconds
        setInterval(update, 5000);
    </script>
</body>
</html>"""

    def log_message(self, format, *args):
        """Suppress logging."""
        pass


def run_server():
    """Run the dashboard server."""
    with socketserver.TCPServer(("127.0.0.1", PORT), DashboardHandler) as httpd:
        print(f"Dashboard running at http://localhost:{PORT}/", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    run_server()
'''

    server_path = os.path.join(swarm_dir, "dashboard-server.py")
    with open(server_path, 'w') as f:
        f.write(server_code)

    # Make executable
    os.chmod(server_path, 0o755)

    return server_path


def start_server(server_path: str, port: int, swarm_dir: str) -> subprocess.Popen:
    """
    Start the dashboard server in the background.

    Args:
        server_path: Path to the server script
        port: Port number
        swarm_dir: Swarm directory

    Returns:
        Subprocess handle
    """
    process = subprocess.Popen(
        [sys.executable, server_path, str(port), swarm_dir],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True  # Detach from parent process
    )

    # Wait briefly for server to start
    time.sleep(0.5)

    # Verify server is running
    if process.poll() is not None:
        stderr = process.stderr.read().decode() if process.stderr else ""
        raise RuntimeError(f"Dashboard server failed to start: {stderr}")

    return process


def export_port(port: int) -> None:
    """
    Export the dashboard port as environment variable.

    Args:
        port: Port number
    """
    os.environ['SWARM_DASHBOARD_PORT'] = str(port)


def generate_url(port: int) -> str:
    """
    Generate the dashboard URL.

    Args:
        port: Port number

    Returns:
        Dashboard URL
    """
    return f"http://localhost:{port}/"


def launch_dashboard(
    swarm_name: str,
    swarm_dir: str,
    agents: Dict[str, Dict[str, Any]],
    port: int = DEFAULT_PORT
) -> str:
    """
    Launch dashboard server and return URL.

    This is the main entry point for launching the swarm dashboard.
    It handles:
    1. Creating swarm-config.json with agent registry
    2. Creating and starting the dashboard server
    3. Exporting the port as environment variable
    4. Returning the dashboard URL

    Args:
        swarm_name: Name of the swarm/project
        swarm_dir: Base directory for the swarm workspace
        agents: Dictionary of agent configurations with structure:
            {
                "agent-1-role": {
                    "role": "Role Name",
                    "wave": 1,
                    "task_id": None,  # Populated after launch
                    "mission": "Agent's mission description"
                }
            }
        port: Preferred port number (default 8080)

    Returns:
        Dashboard URL string (e.g., "http://localhost:8080/")

    Raises:
        RuntimeError: If no port is available or server fails to start

    Example:
        >>> url = launch_dashboard(
        ...     swarm_name="my-project",
        ...     swarm_dir="/workspace/my-project",
        ...     agents={
        ...         "agent-1-core": {"role": "Core", "wave": 1, "mission": "Setup"},
        ...         "agent-2-api": {"role": "API", "wave": 2, "mission": "Build API"},
        ...     }
        ... )
        >>> print(url)
        http://localhost:8080/
    """
    # Ensure swarm directory exists
    Path(swarm_dir).mkdir(parents=True, exist_ok=True)

    # 1. Select available port
    selected_port = select_port(port)

    # 2. Write swarm-config.json
    config_path = create_swarm_config(swarm_name, swarm_dir, agents, selected_port)

    # 3. Create dashboard server script
    server_path = create_dashboard_server(swarm_dir)

    # 4. Start server in background
    process = start_server(server_path, selected_port, swarm_dir)

    # Store process ID for later cleanup
    pid_path = os.path.join(swarm_dir, ".dashboard.pid")
    with open(pid_path, 'w') as f:
        f.write(str(process.pid))

    # 5. Export port
    export_port(selected_port)

    # 6. Return URL
    url = generate_url(selected_port)

    return url


def find_task_output_file(task_id: str, task_dir: Optional[str] = None) -> Optional[str]:
    """
    Find the output file for a task ID.

    Searches common locations for Claude Code task output files.

    Args:
        task_id: The task ID to find output for
        task_dir: Optional explicit task directory

    Returns:
        Path to output file if found, None otherwise
    """
    # Common task output locations
    search_paths = []

    if task_dir:
        search_paths.append(os.path.join(task_dir, f"{task_id}.output"))

    # Standard Claude Code task directories
    search_paths.extend([
        f"/tmp/claude-tasks/{task_id}.output",
        f"/tmp/claude-1000/{task_id}.output",
        os.path.expanduser(f"~/.claude/tasks/{task_id}.output"),
    ])

    # Also check TASK_DIR environment variable
    env_task_dir = os.getenv('TASK_DIR')
    if env_task_dir:
        search_paths.insert(0, os.path.join(env_task_dir, f"{task_id}.output"))

    for path in search_paths:
        if os.path.exists(path):
            return path

    return None


def create_agent_output_symlink(
    swarm_dir: str,
    agent_id: str,
    task_id: str,
    task_dir: Optional[str] = None
) -> Optional[str]:
    """
    Create a symlink from agent directory to task output file.

    This enables the dashboard to find and parse live activity data
    for each agent by looking in a predictable location.

    Args:
        swarm_dir: Base directory for the swarm
        agent_id: Agent identifier (e.g., "agent-1-core")
        task_id: Task ID returned from Task tool
        task_dir: Optional explicit task directory

    Returns:
        Path to created symlink, or None if output file not found
    """
    # Create agent directory if it doesn't exist
    agent_dir = os.path.join(swarm_dir, agent_id)
    Path(agent_dir).mkdir(parents=True, exist_ok=True)

    # Find the actual output file
    output_file = find_task_output_file(task_id, task_dir)

    if not output_file:
        # Output file may not exist yet - create a placeholder path
        # The dashboard will poll for it
        if task_dir:
            output_file = os.path.join(task_dir, f"{task_id}.output")
        else:
            output_file = f"/tmp/claude-tasks/{task_id}.output"

    # Create symlink in agent directory
    symlink_path = os.path.join(agent_dir, "output.jsonl")

    # Remove existing symlink if present
    if os.path.islink(symlink_path):
        os.unlink(symlink_path)
    elif os.path.exists(symlink_path):
        os.remove(symlink_path)

    try:
        os.symlink(output_file, symlink_path)
        return symlink_path
    except OSError as e:
        # Symlink creation may fail on some systems
        # Fall back to storing the path in config
        return None


def update_agent_task_id(
    swarm_dir: str,
    agent_id: str,
    task_id: str,
    task_dir: Optional[str] = None,
    create_symlink: bool = True
) -> None:
    """
    Update an agent's task_id in swarm-config.json and create output symlink.

    Call this after launching each agent to record its task ID and enable
    live activity tracking in the dashboard.

    Args:
        swarm_dir: Base directory for the swarm
        agent_id: Agent identifier (e.g., "agent-1-core")
        task_id: Task ID returned from Task tool
        task_dir: Optional explicit task directory for output files
        create_symlink: Whether to create symlink to output file (default True)

    Example:
        >>> # After launching an agent with Task tool
        >>> update_agent_task_id(
        ...     swarm_dir="/workspace/my-project",
        ...     agent_id="agent-1-core",
        ...     task_id="abc123def456"
        ... )
    """
    config_path = os.path.join(swarm_dir, "swarm-config.json")

    with open(config_path, 'r') as f:
        config = json.load(f)

    if agent_id in config.get("agents", {}):
        config["agents"][agent_id]["task_id"] = task_id
        config["agents"][agent_id]["status"] = "in_progress"
        config["agents"][agent_id]["started_at"] = datetime.utcnow().isoformat() + "Z"

        # Store task_dir if provided
        if task_dir:
            config["task_dir"] = task_dir

    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)

    # Create symlink to output file for live activity tracking
    if create_symlink:
        symlink_path = create_agent_output_symlink(
            swarm_dir, agent_id, task_id, task_dir or config.get("task_dir")
        )
        if symlink_path:
            # Update config with symlink path
            with open(config_path, 'r') as f:
                config = json.load(f)
            if agent_id in config.get("agents", {}):
                config["agents"][agent_id]["output_symlink"] = symlink_path
            with open(config_path, 'w') as f:
                json.dump(config, f, indent=2)


def stop_dashboard(swarm_dir: str) -> bool:
    """
    Stop the dashboard server.

    Args:
        swarm_dir: Base directory for the swarm

    Returns:
        True if server was stopped, False if not running
    """
    pid_path = os.path.join(swarm_dir, ".dashboard.pid")

    if not os.path.exists(pid_path):
        return False

    try:
        with open(pid_path, 'r') as f:
            pid = int(f.read().strip())

        os.kill(pid, 15)  # SIGTERM
        os.remove(pid_path)
        return True
    except (ProcessLookupError, ValueError, FileNotFoundError):
        return False


def main():
    """Command-line interface for launch-dashboard."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Launch swarm dashboard for agent-architect"
    )
    parser.add_argument(
        "--name", "-n",
        required=True,
        help="Swarm/project name"
    )
    parser.add_argument(
        "--dir", "-d",
        required=True,
        help="Swarm directory path"
    )
    parser.add_argument(
        "--port", "-p",
        type=int,
        default=DEFAULT_PORT,
        help=f"Preferred port (default: {DEFAULT_PORT})"
    )
    parser.add_argument(
        "--agents", "-a",
        type=str,
        default="{}",
        help="Agent configuration as JSON string"
    )
    parser.add_argument(
        "--stop",
        action="store_true",
        help="Stop the dashboard server"
    )

    args = parser.parse_args()

    if args.stop:
        if stop_dashboard(args.dir):
            print("Dashboard stopped")
        else:
            print("Dashboard was not running")
        return

    try:
        agents = json.loads(args.agents)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON for agents: {args.agents}", file=sys.stderr)
        sys.exit(1)

    try:
        url = launch_dashboard(
            swarm_name=args.name,
            swarm_dir=args.dir,
            agents=agents,
            port=args.port
        )
        print(f"Dashboard launched: {url}")
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
