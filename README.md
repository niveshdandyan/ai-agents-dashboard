# AI Agents Dashboard

Real-time monitoring dashboard for AI agent swarms with a beautiful, auto-refreshing web UI.

```
┌─────────────────────────────────────────────────────────────────┐
│                    AI AGENTS DASHBOARD v6                       │
│            "See your agents work in real-time"                  │
├─────────────────────────────────────────────────────────────────┤
│  Agent 1 [████████████████████] 100% COMPLETED  (5m ago)       │
│  Agent 2 [██████████░░░░░░░░░░]  50% Running... (2s ago)       │
│  Agent 3 [████████░░░░░░░░░░░░]  40% IDLE       (90s ago)      │
│  Agent 4 [░░░░░░░░░░░░░░░░░░░░]   0% Pending                   │
└─────────────────────────────────────────────────────────────────┘
```

## Features

- **Real-time Updates**: Auto-refreshes every 2 seconds without page reload
- **Smart Completion Detection**: Auto-detects when agents finish based on:
  - File modification timestamps
  - Completion markers in output
  - Idle time thresholds (2 minutes = completed)
- **Last Activity Tracking**: Shows "Last activity: Xs/Xm/Xh ago" for each agent
- **Idle State Detection**: Agents idle >60s shown in teal "IDLE" state
- **Beautiful UI**: Capybara-inspired natural color palette with light/dark themes
- **Wave Visualization**: Agents grouped by execution wave/phase
- **Progress Tracking**: Per-agent progress bars with activity descriptions
- **Status Badges**: Running (coral pulse), Idle (teal), Completed (moss green), Failed (terra cotta), Pending (sandy brown)
- **Clickable Agent Details**: Click any agent to see live activity feed, tools used, files created
- **Mobile Responsive**: Works on phone screens
- **Zero Dependencies**: Pure Python stdlib + vanilla HTML/CSS/JS
- **Single File**: Self-contained with embedded HTML (no external files needed)

## Installation

### Option 1: As Claude Code Skill (Recommended)

```bash
# Clone the repository
git clone https://github.com/niveshdandyan/ai-agents-dashboard.git

# Copy to Claude Code skills directory
mkdir -p ~/.claude/skills/ai-agents-dashboard
cp ai-agents-dashboard/*.py ~/.claude/skills/ai-agents-dashboard/
cp ai-agents-dashboard/SKILL.md ~/.claude/skills/ai-agents-dashboard/
```

### Option 2: Standalone Server

```bash
# Clone the repository
git clone https://github.com/niveshdandyan/ai-agents-dashboard.git

# Run the server directly
cd ai-agents-dashboard
python3 ai-agents-dashboard-server.py
```

## Quick Start

### 1. Create Swarm Configuration

Create `swarm-config.json` in your project directory:

```json
{
  "swarm_name": "My Project Swarm",
  "start_time": "2026-02-05T14:00:00Z",
  "agents": {
    "agent-1": {
      "role": "Core Architect",
      "wave": 1,
      "task_id": "abc123",
      "mission": "Set up project structure"
    },
    "agent-2": {
      "role": "Backend Developer",
      "wave": 2,
      "task_id": "def456",
      "mission": "Build API endpoints"
    }
  }
}
```

### 2. Launch Dashboard

```bash
# Set environment variables
export SWARM_DIR="/workspace/my-project"
export SWARM_NAME="My Project Swarm"
export DASHBOARD_PORT=8080

# Start server
python3 ai-agents-dashboard-server.py &

# Open in browser
open http://localhost:8080
```

### 3. Using the Launcher Utility

```python
from launch_dashboard import launch_dashboard, update_agent_task_id

# Launch dashboard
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

# Update agent task IDs after launching agents
update_agent_task_id(
    swarm_dir="/workspace/my-project",
    agent_id="agent-1-core",
    task_id="abc123def456"
)
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SWARM_DIR` | Current directory | Directory containing swarm-config.json and agent folders |
| `TASK_DIR` | `/tmp/claude-1000` | Directory containing task output files |
| `DASHBOARD_PORT` | `8080` | HTTP server port |
| `SWARM_NAME` | From config | Display name for the swarm |

### Internal Thresholds

| Constant | Default | Description |
|----------|---------|-------------|
| `IDLE_THRESHOLD_SECONDS` | 60 | Seconds of inactivity before agent marked "idle" |
| `COMPLETION_THRESHOLD_SECONDS` | 120 | Seconds of inactivity before agent marked "completed" |

## API Endpoints

### GET /
Returns the dashboard HTML page.

### GET /api/status
Returns JSON with full swarm status:

```json
{
  "swarm_name": "My Project",
  "start_time": "2026-02-05T14:00:00Z",
  "overall_progress": 60,
  "completed_count": 3,
  "running_count": 1,
  "idle_count": 1,
  "failed_count": 0,
  "pending_count": 1,
  "agents": { ... }
}
```

### GET /api/agent/{agent-id}
Returns detailed information about a specific agent including live events.

### GET /health
Returns `{"status": "ok", "version": "v6"}` for health checks.

## Color Palette

Capybara-inspired natural colors:

| Color | Hex | Usage |
|-------|-----|-------|
| Wetland Moss | `#7D9B76` | Success/Completed |
| River Teal | `#7BA3A8` | Idle state |
| Coral | `#FF6B4A` | Running/Active |
| Terra Cotta | `#C67A6B` | Errors/Failed |
| Sandy Brown | `#9B8B7A` | Pending |

## Files

```
ai-agents-dashboard/
├── README.md                     # This file
├── SKILL.md                      # Claude Code skill documentation
├── LICENSE                       # MIT License
├── ai-agents-dashboard-server.py # Main server (self-contained)
└── launch-dashboard.py           # Launcher utility script
```

## Screenshots

### Light Theme
The dashboard features a clean, warm design with cream backgrounds and coral accents.

### Dark Theme
Toggle dark mode for a darker interface with preserved color contrast.

### Agent Detail Panel
Click any agent card to see:
- Full status information
- Mission description
- Tool usage statistics
- Files created list
- Live Activity Feed

## Troubleshooting

### Agents showing "idle" when they should be "running"?
- Check that `TASK_DIR` points to the correct location
- Verify the task output files are being updated

### Agents showing "running" when they've finished?
- Add a completion marker to your agent output (e.g., print "Task completed")
- Or wait for the 120-second idle threshold

### Port already in use?
```bash
# Find process using port
lsof -i :8080

# Use different port
export DASHBOARD_PORT=8081
```

## Version History

### v6.0.0 (Current)
- Self-contained server with embedded HTML
- Line-by-line JSON parsing
- Memory-efficient FilePositionTracker and BoundedParseCache
- Capybara-inspired color palette
- Health endpoint with version info

### v3.0.0
- Smart completion detection
- Last activity timestamp display
- Idle state detection

### v2.0.0
- Clickable agent cards with detail panel
- Live activity feed
- Tool usage statistics

### v1.0.0
- Initial release with basic status monitoring

## License

MIT License - see [LICENSE](LICENSE) file.

## Credits

Built for monitoring AI agent swarms in real-time.

*"Agents building the dashboard that monitors agents."*
