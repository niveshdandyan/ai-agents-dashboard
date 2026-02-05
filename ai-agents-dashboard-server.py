#!/usr/bin/env python3
"""
Swarm Dashboard Server v6 - With Embedded HTML and Improved Parser
===================================================================
Self-contained dashboard server with:
- Embedded HTML (no external file dependency)
- Line-by-line JSON parsing (replaces regex)
- FilePositionTracker for incremental reads
- BoundedParseCache with LRU eviction
- Capybara-inspired color palette
"""

import os
import sys
import json
import signal
import logging
import glob
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from typing import Dict, List, Optional, Any, Tuple

# Configuration
SWARM_DIR = os.getenv('SWARM_DIR', '/workspace/project')
TASK_DIR = os.getenv('TASK_DIR', '/tmp/claude-1000')
PORT = int(os.getenv('DASHBOARD_PORT', '8080'))
SWARM_NAME = os.getenv('SWARM_NAME', 'Agent Swarm')

IDLE_THRESHOLD_SECONDS = 60
COMPLETION_THRESHOLD_SECONDS = 120
MAX_CACHE_SIZE = 50
MAX_LIVE_EVENTS = 30
MAX_CONTENT_LENGTH = 200

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

SERVER_START_TIME = datetime.utcnow().isoformat() + 'Z'

COMPLETION_MARKERS = [
    'EVOLUTION COMPLETE',
    'Task completed',
    'All tasks completed',
    'status": "completed"',
    'Successfully completed',
    'Finished all',
    'COMPLETED',
    'Done!',
]

# =============================================================================
# Embedded Dashboard HTML
# =============================================================================

DASHBOARD_HTML = '''<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="Swarm Dashboard v5 - Capybara-Inspired Color Palette">
  <title>Swarm Dashboard v5</title>

  <!-- Google Fonts -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Courier+Prime:wght@400;700&display=swap" rel="stylesheet">

  <style>
    /* ==============================================
       DESIGN TOKENS - CSS Custom Properties
       ============================================== */
    :root {
      /* Colors - Background */
      --color-bg-primary: #F9F6F1;
      --color-bg-secondary: #F0EEE7;
      --color-bg-card: #FFFFFF;
      --color-bg-overlay: rgba(0, 0, 0, 0.5);

      /* Colors - Text */
      --color-text-primary: #111827;
      --color-text-secondary: #6b7280;
      --color-text-muted: #9ca3af;
      --color-text-inverse: #ffffff;

      /* Colors - Border */
      --color-border: #e5e7eb;
      --color-border-muted: #d1d5db;
      --color-border-focus: #FF6B4A;

      /* Colors - Accent (Coral) */
      --color-coral: #FF6B4A;
      --color-coral-light: #FF7A5C;
      --color-coral-hover: #e55a3a;
      --color-coral-bg: rgba(255, 107, 74, 0.1);

      /* Colors - Status (Capybara-Inspired Natural Palette) */
      --color-success: #7D9B76;
      --color-success-bg: rgba(125, 155, 118, 0.12);
      --color-warning: #D4A76A;
      --color-warning-bg: rgba(212, 167, 106, 0.12);
      --color-error: #C67A6B;
      --color-error-bg: rgba(198, 122, 107, 0.12);
      --color-status-running: #FF6B4A;
      --color-status-idle: #7BA3A8;
      --color-status-pending: #9B8B7A;
      --color-status-complete: #7D9B76;

      /* Typography */
      --font-heading: 'Instrument Serif', Georgia, serif;
      --font-body: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif;
      --font-mono: 'Courier Prime', 'SF Mono', Monaco, 'Courier New', monospace;

      /* Font Sizes */
      --font-size-xs: 0.75rem;
      --font-size-sm: 0.875rem;
      --font-size-base: 1rem;
      --font-size-lg: 1.125rem;
      --font-size-xl: 1.25rem;
      --font-size-2xl: 1.5rem;
      --font-size-3xl: 1.875rem;
      --font-size-4xl: 2.25rem;

      /* Spacing */
      --space-1: 0.25rem;
      --space-2: 0.5rem;
      --space-3: 0.75rem;
      --space-4: 1rem;
      --space-5: 1.25rem;
      --space-6: 1.5rem;
      --space-8: 2rem;
      --space-10: 2.5rem;
      --space-12: 3rem;

      /* Border Radius */
      --radius-sm: 0.125rem;
      --radius-md: 0.375rem;
      --radius-lg: 0.5rem;
      --radius-xl: 0.75rem;
      --radius-2xl: 1rem;
      --radius-full: 9999px;

      /* Shadows */
      --shadow-sm: 0 1px 2px 0 rgb(0 0 0 / 0.05);
      --shadow-md: 0 4px 6px -1px rgb(0 0 0 / 0.1);
      --shadow-lg: 0 10px 15px -3px rgb(0 0 0 / 0.1);
      --shadow-xl: 0 20px 25px -5px rgb(0 0 0 / 0.1);
      --shadow-card: 0 1px 3px rgba(0, 0, 0, 0.03);
      --shadow-card-hover: 0 8px 24px rgba(0, 0, 0, 0.1);

      /* Gradients */
      --gradient-coral: linear-gradient(135deg, #FF6B4A 0%, #FF8A6B 100%);
      --gradient-success: linear-gradient(135deg, #7D9B76 0%, #8FAD82 50%, #9AAD7A 100%);
      --gradient-idle: linear-gradient(135deg, #7BA3A8 0%, #8EB3B8 100%);
      --gradient-warm-bg: linear-gradient(180deg, #F9F6F1 0%, #F0EEE7 100%);

      /* Transitions */
      --transition-fast: 150ms ease;
      --transition-default: 200ms ease;
      --transition-slow: 300ms ease;
    }

    /* Dark Mode */
    [data-theme="dark"] {
      --color-bg-primary: #121212;
      --color-bg-secondary: #1a1a1a;
      --color-bg-card: #2a2a2a;
      --color-bg-overlay: rgba(0, 0, 0, 0.7);
      --color-text-primary: #ffffff;
      --color-text-secondary: #9ca3af;
      --color-text-muted: #6b7280;
      --color-text-inverse: #111827;
      --color-border: #374151;
      --color-border-muted: #4b5563;
      --color-coral-bg: rgba(255, 107, 74, 0.15);
      --color-success-bg: rgba(125, 155, 118, 0.15);
      --color-warning-bg: rgba(212, 167, 106, 0.15);
      --color-error-bg: rgba(198, 122, 107, 0.15);
      --shadow-card: 0 1px 3px rgba(0, 0, 0, 0.1);
      --shadow-card-hover: 0 8px 24px rgba(0, 0, 0, 0.3);
      --gradient-warm-bg: linear-gradient(180deg, #121212 0%, #1a1a1a 100%);
    }

    /* ==============================================
       BASE STYLES - Reset & Typography
       ============================================== */
    *, *::before, *::after {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    html, body {
      min-height: 100vh;
    }

    body {
      font-family: var(--font-body);
      font-size: var(--font-size-base);
      line-height: 1.5;
      color: var(--color-text-primary);
      background: var(--gradient-warm-bg);
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
    }

    h1, h2, h3, h4 {
      font-family: var(--font-heading);
      font-weight: 400;
      line-height: 1.25;
    }

    /* Custom Scrollbar */
    ::-webkit-scrollbar {
      width: 8px;
      height: 8px;
    }

    ::-webkit-scrollbar-track {
      background: var(--color-bg-secondary);
      border-radius: var(--radius-full);
    }

    ::-webkit-scrollbar-thumb {
      background: var(--color-border-muted);
      border-radius: var(--radius-full);
    }

    ::-webkit-scrollbar-thumb:hover {
      background: var(--color-coral);
    }

    /* ==============================================
       LAYOUT STYLES
       ============================================== */
    .app {
      display: flex;
      min-height: 100vh;
      width: 100%;
      position: relative;
      overflow: hidden;
    }

    .main-panel {
      flex: 1;
      min-width: 0;
      overflow-y: auto;
      overflow-x: hidden;
      transition: margin-right var(--transition-slow);
    }

    .app.detail-open .main-panel {
      margin-right: 480px;
    }

    .container {
      width: 100%;
      max-width: 1400px;
      margin: 0 auto;
      padding: 0 var(--space-6);
    }

    /* ==============================================
       HEADER STYLES
       ============================================== */
    .dashboard-header {
      padding: var(--space-6) 0;
    }

    .header-content {
      display: flex;
      flex-direction: column;
      gap: var(--space-6);
    }

    .header-top {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      justify-content: space-between;
      gap: var(--space-4);
    }

    .header-title-section {
      display: flex;
      flex-direction: column;
      gap: var(--space-2);
    }

    .header-title-wrapper {
      display: flex;
      align-items: center;
      gap: var(--space-3);
    }

    .pulse-indicator {
      width: 12px;
      height: 12px;
      border-radius: var(--radius-full);
      background: var(--color-status-running);
      position: relative;
      flex-shrink: 0;
    }

    .pulse-indicator::before {
      content: '';
      position: absolute;
      inset: -4px;
      border-radius: var(--radius-full);
      background: var(--color-status-running);
      opacity: 0;
      animation: pulse-ring 2s ease-out infinite;
    }

    .pulse-indicator.completed {
      background: var(--color-success);
    }

    .pulse-indicator.completed::before {
      animation: none;
    }

    @keyframes pulse-ring {
      0% { transform: scale(1); opacity: 0.4; }
      100% { transform: scale(2); opacity: 0; }
    }

    .dashboard-title {
      font-size: var(--font-size-4xl);
      color: var(--color-text-primary);
    }

    .swarm-name {
      font-family: var(--font-heading);
      font-size: var(--font-size-lg);
      font-weight: 400;
      color: var(--color-text-secondary);
    }

    .header-meta {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: var(--space-1);
    }

    .meta-item {
      display: flex;
      align-items: center;
      gap: var(--space-2);
      font-size: var(--font-size-sm);
      color: var(--color-text-muted);
    }

    .meta-value {
      font-family: var(--font-mono);
      color: var(--color-text-primary);
    }

    .header-actions {
      display: flex;
      align-items: center;
      gap: var(--space-3);
    }

    .theme-toggle {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 40px;
      height: 40px;
      border-radius: var(--radius-full);
      background: var(--color-bg-card);
      border: 1px solid var(--color-border);
      color: var(--color-text-secondary);
      cursor: pointer;
      transition: var(--transition-default);
    }

    .theme-toggle:hover {
      background: var(--color-bg-secondary);
      color: var(--color-text-primary);
    }

    /* ==============================================
       STATS BAR STYLES
       ============================================== */
    .stats-bar {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-4);
    }

    .stat-card {
      display: flex;
      flex-direction: column;
      gap: var(--space-1);
      padding: var(--space-4) var(--space-5);
      background: var(--color-bg-card);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-xl);
      box-shadow: var(--shadow-card);
      min-width: 120px;
      transition: var(--transition-default);
    }

    .stat-card:hover {
      box-shadow: var(--shadow-md);
      transform: translateY(-1px);
    }

    .stat-label {
      font-size: var(--font-size-xs);
      font-weight: 500;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--color-text-muted);
    }

    .stat-value {
      font-size: var(--font-size-2xl);
      font-weight: 600;
      line-height: 1;
    }

    .stat-value.running { color: var(--color-status-running); }
    .stat-value.completed { color: var(--color-success); }
    .stat-value.failed { color: var(--color-error); }
    .stat-value.pending { color: var(--color-status-pending); }
    .stat-value.idle { color: var(--color-status-idle); }

    /* ==============================================
       PROGRESS SECTION STYLES
       ============================================== */
    .progress-section {
      background: var(--color-bg-card);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-2xl);
      padding: var(--space-5) var(--space-6);
      box-shadow: var(--shadow-card);
      margin-bottom: var(--space-6);
    }

    .progress-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: var(--space-3);
    }

    .progress-title {
      font-family: var(--font-body);
      font-size: var(--font-size-sm);
      font-weight: 600;
      color: var(--color-text-secondary);
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }

    .progress-percentage {
      font-size: var(--font-size-lg);
      font-weight: 700;
      color: var(--color-text-primary);
    }

    .progress-percentage.complete {
      color: var(--color-success);
    }

    .progress-bar-container {
      position: relative;
      width: 100%;
      height: 12px;
      background: var(--color-bg-secondary);
      border-radius: var(--radius-full);
      overflow: hidden;
    }

    .progress-bar-fill {
      position: absolute;
      top: 0;
      left: 0;
      height: 100%;
      background: var(--gradient-coral);
      border-radius: var(--radius-full);
      transition: width var(--transition-slow);
    }

    .progress-bar-fill.complete {
      background: var(--gradient-success);
    }

    .progress-bar-fill.active::after {
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.3) 50%, transparent 100%);
      animation: progressShimmer 1.5s ease-in-out infinite;
    }

    @keyframes progressShimmer {
      0% { transform: translateX(-100%); }
      100% { transform: translateX(100%); }
    }

    /* ==============================================
       AGENTS GRID STYLES
       ============================================== */
    .agents-container {
      display: flex;
      flex-direction: column;
      gap: var(--space-8);
      padding-bottom: var(--space-12);
    }

    .agents-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
      gap: var(--space-4);
    }

    /* ==============================================
       AGENT CARD STYLES
       ============================================== */
    .agent-card {
      position: relative;
      background: var(--color-bg-card);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-2xl);
      padding: var(--space-6);
      box-shadow: var(--shadow-card);
      cursor: pointer;
      transition: transform var(--transition-default), box-shadow var(--transition-default);
      overflow: hidden;
    }

    .agent-card::before {
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      width: 4px;
      height: 100%;
      background: var(--color-border-muted);
      transition: background var(--transition-default);
    }

    .agent-card.running::before { background: var(--color-status-running); }
    .agent-card.completed::before { background: var(--color-success); }
    .agent-card.failed::before { background: var(--color-error); }
    .agent-card.pending::before { background: var(--color-status-pending); }
    .agent-card.idle::before { background: var(--color-status-idle); }

    .agent-card:hover {
      transform: translateY(-2px);
      box-shadow: var(--shadow-card-hover);
    }

    .agent-card.selected {
      border-color: var(--color-coral);
      background: var(--color-bg-secondary);
    }

    .agent-card__header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: var(--space-2);
    }

    .agent-card__role {
      font-family: var(--font-heading);
      font-size: var(--font-size-xl);
      font-weight: 600;
      color: var(--color-text-primary);
    }

    .agent-card__last-activity {
      font-size: var(--font-size-xs);
      color: var(--color-text-muted);
      margin-bottom: var(--space-3);
    }

    .agent-card__last-activity.stale {
      color: var(--color-warning);
    }

    .agent-card__progress {
      height: 6px;
      background: var(--color-bg-secondary);
      border-radius: var(--radius-full);
      overflow: hidden;
      margin-bottom: var(--space-3);
    }

    .agent-card__progress-fill {
      height: 100%;
      background: var(--gradient-coral);
      border-radius: var(--radius-full);
      transition: width var(--transition-slow);
    }

    .agent-card__progress-fill.completed {
      background: var(--gradient-success);
    }

    .agent-card__progress-fill.idle {
      background: var(--gradient-idle);
    }

    .agent-card__meta {
      display: flex;
      justify-content: space-between;
      font-size: var(--font-size-sm);
      color: var(--color-text-secondary);
    }

    .agent-card__tools {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-2);
      margin-top: var(--space-3);
    }

    .tool-badge {
      display: inline-flex;
      align-items: center;
      gap: var(--space-1);
      background: var(--color-bg-secondary);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-full);
      padding: var(--space-1) var(--space-3);
      font-size: var(--font-size-xs);
      font-weight: 500;
      color: var(--color-text-secondary);
    }

    /* ==============================================
       STATUS BADGE STYLES
       ============================================== */
    .status-badge {
      display: inline-flex;
      align-items: center;
      gap: var(--space-1);
      padding: var(--space-1) var(--space-3);
      border-radius: var(--radius-full);
      font-size: var(--font-size-xs);
      font-weight: 500;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }

    .status-badge.running {
      background: var(--color-coral-bg);
      color: var(--color-status-running);
      animation: pulse 2s ease-in-out infinite;
    }

    .status-badge.completed {
      background: var(--color-success-bg);
      color: var(--color-success);
    }

    .status-badge.failed {
      background: var(--color-error-bg);
      color: var(--color-error);
    }

    .status-badge.pending {
      background: rgba(155, 139, 122, 0.12);
      color: var(--color-status-pending);
    }

    .status-badge.idle {
      background: rgba(123, 163, 168, 0.12);
      color: var(--color-status-idle);
    }

    @keyframes pulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.7; }
    }

    /* ==============================================
       DETAIL PANEL STYLES
       ============================================== */
    .detail-panel {
      position: fixed;
      top: 0;
      right: 0;
      width: 480px;
      height: 100vh;
      display: flex;
      flex-direction: column;
      background: var(--color-bg-card);
      border-left: 1px solid var(--color-border);
      box-shadow: var(--shadow-xl);
      transform: translateX(100%);
      transition: transform var(--transition-slow);
      z-index: 300;
      overflow: hidden;
    }

    .detail-panel.open,
    .app.detail-open .detail-panel {
      transform: translateX(0);
    }

    .detail-panel-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: var(--space-4) var(--space-6);
      border-bottom: 1px solid var(--color-border);
      flex-shrink: 0;
    }

    .detail-panel-title h2 {
      font-family: var(--font-heading);
      font-size: var(--font-size-xl);
      color: var(--color-text-primary);
    }

    .detail-panel-subtitle {
      font-size: var(--font-size-sm);
      color: var(--color-text-muted);
    }

    .detail-panel-close {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 36px;
      height: 36px;
      border: none;
      background: transparent;
      color: var(--color-text-muted);
      cursor: pointer;
      border-radius: var(--radius-lg);
      transition: var(--transition-fast);
    }

    .detail-panel-close:hover {
      background: var(--color-bg-secondary);
      color: var(--color-text-primary);
    }

    .detail-panel-content {
      flex: 1;
      overflow-y: auto;
      padding: var(--space-6);
    }

    .detail-section {
      margin-bottom: var(--space-6);
    }

    .detail-section:last-child {
      margin-bottom: 0;
    }

    .detail-section-title {
      font-size: var(--font-size-sm);
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--color-text-muted);
      margin-bottom: var(--space-3);
      padding-bottom: var(--space-2);
      border-bottom: 1px solid var(--color-border);
    }

    .detail-info-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: var(--space-3);
    }

    .detail-info-item {
      background: var(--color-bg-secondary);
      padding: var(--space-3);
      border-radius: var(--radius-lg);
    }

    .detail-info-item.full-width {
      grid-column: 1 / -1;
    }

    .detail-info-label {
      font-size: var(--font-size-xs);
      color: var(--color-text-muted);
      text-transform: uppercase;
    }

    .detail-info-value {
      font-size: var(--font-size-base);
      font-weight: 500;
      color: var(--color-text-primary);
      margin-top: var(--space-1);
    }

    .detail-tools-grid {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-2);
    }

    .tool-stat {
      background: var(--color-bg-secondary);
      padding: var(--space-2) var(--space-3);
      border-radius: var(--radius-md);
      display: flex;
      align-items: center;
      gap: var(--space-2);
    }

    .tool-name {
      font-size: var(--font-size-sm);
    }

    .tool-count {
      font-size: var(--font-size-sm);
      color: var(--color-coral);
      font-weight: 600;
    }

    /* Activity Feed */
    .activity-feed {
      background: var(--color-bg-primary);
      border-radius: var(--radius-lg);
      max-height: 400px;
      overflow-y: auto;
      font-family: var(--font-mono);
      font-size: var(--font-size-sm);
    }

    .activity-item {
      padding: var(--space-3) var(--space-4);
      border-bottom: 1px solid var(--color-border);
      display: flex;
      gap: var(--space-3);
      align-items: flex-start;
    }

    .activity-item:last-child {
      border-bottom: none;
    }

    .activity-icon {
      width: 24px;
      height: 24px;
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      border-radius: var(--radius-md);
      font-size: var(--font-size-xs);
    }

    .activity-icon.tool {
      background: rgba(59, 130, 246, 0.2);
      color: #3b82f6;
    }

    .activity-icon.thinking {
      background: rgba(123, 163, 168, 0.2);
      color: #7BA3A8;
    }

    .activity-icon.result {
      background: var(--color-success-bg);
      color: var(--color-success);
    }

    .activity-content {
      flex: 1;
      overflow: hidden;
      word-break: break-word;
    }

    .activity-tool {
      color: var(--color-coral);
      font-weight: 500;
    }

    .activity-text {
      color: var(--color-text-secondary);
      margin-top: var(--space-1);
    }

    /* Files List */
    .files-list {
      background: var(--color-bg-primary);
      border-radius: var(--radius-lg);
      overflow: hidden;
    }

    .file-item {
      padding: var(--space-3) var(--space-4);
      border-bottom: 1px solid var(--color-border);
      display: flex;
      align-items: center;
      gap: var(--space-2);
      font-family: var(--font-mono);
      font-size: var(--font-size-sm);
    }

    .file-item:last-child {
      border-bottom: none;
    }

    .file-icon {
      color: var(--color-text-muted);
    }

    /* Overlay */
    .overlay {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.5);
      opacity: 0;
      visibility: hidden;
      transition: var(--transition-slow);
      z-index: 200;
    }

    .app.detail-open .overlay {
      opacity: 1;
      visibility: visible;
    }

    /* Connection Status */
    .connection-status {
      position: fixed;
      bottom: var(--space-4);
      left: var(--space-4);
      display: flex;
      align-items: center;
      gap: var(--space-2);
      padding: var(--space-2) var(--space-4);
      background: var(--color-bg-card);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-full);
      font-size: var(--font-size-sm);
      color: var(--color-text-secondary);
      box-shadow: var(--shadow-md);
      z-index: 100;
    }

    .connection-status.connected {
      border-color: var(--color-success);
    }

    .connection-status.disconnected {
      border-color: var(--color-error);
      color: var(--color-error);
    }

    .connection-status .status-dot {
      width: 8px;
      height: 8px;
      border-radius: var(--radius-full);
    }

    .connection-status.connected .status-dot {
      background: var(--color-success);
      animation: pulse 2s ease-in-out infinite;
    }

    .connection-status.disconnected .status-dot {
      background: var(--color-error);
    }

    /* ==============================================
       RESPONSIVE STYLES
       ============================================== */
    @media screen and (max-width: 1024px) {
      .container {
        padding: 0 var(--space-4);
      }

      .app.detail-open .main-panel {
        margin-right: 400px;
      }

      .detail-panel {
        width: 400px;
      }

      .agents-grid {
        grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
      }

      .dashboard-title {
        font-size: var(--font-size-3xl);
      }
    }

    @media screen and (max-width: 639px) {
      .container {
        padding: 0 var(--space-3);
      }

      .app.detail-open .main-panel {
        margin-right: 0;
      }

      .detail-panel {
        width: 100%;
        max-width: 100vw;
      }

      .header-top {
        flex-direction: column;
        align-items: flex-start;
      }

      .header-meta {
        align-items: flex-start;
        flex-direction: row;
        flex-wrap: wrap;
        gap: var(--space-3);
      }

      .dashboard-title {
        font-size: var(--font-size-2xl);
      }

      .stats-bar {
        flex-wrap: nowrap;
        overflow-x: auto;
        padding-bottom: var(--space-2);
        -webkit-overflow-scrolling: touch;
      }

      .stat-card {
        flex-shrink: 0;
        min-width: 110px;
      }

      .agents-grid {
        grid-template-columns: 1fr;
      }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
      }
    }

    /* Empty state */
    .empty-state {
      text-align: center;
      padding: var(--space-12) var(--space-6);
      color: var(--color-text-muted);
    }
  </style>
</head>
<body class="no-theme-transition">
  <div class="app" id="app">
    <!-- Main Panel -->
    <div class="main-panel">
      <div class="container">
        <!-- Dashboard Header -->
        <header class="dashboard-header">
          <div class="header-content">
            <!-- Top Section: Title and Meta -->
            <div class="header-top">
              <div class="header-title-section">
                <div class="header-title-wrapper">
                  <div class="pulse-indicator" id="pulse-indicator"></div>
                  <h1 class="dashboard-title">Swarm Dashboard</h1>
                </div>
                <p class="swarm-name" id="swarm-name">Loading...</p>
              </div>

              <div class="header-actions">
                <div class="header-meta">
                  <div class="meta-item">
                    <span class="meta-label">Elapsed:</span>
                    <span class="meta-value" id="elapsed-time">--:--:--</span>
                  </div>
                  <div class="meta-item">
                    <span class="meta-label">Updated:</span>
                    <span class="meta-value" id="last-updated">Just now</span>
                  </div>
                </div>
                <button class="theme-toggle" id="theme-toggle" aria-label="Toggle theme">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="12" cy="12" r="5"></circle>
                    <line x1="12" y1="1" x2="12" y2="3"></line>
                    <line x1="12" y1="21" x2="12" y2="23"></line>
                    <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
                    <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
                    <line x1="1" y1="12" x2="3" y2="12"></line>
                    <line x1="21" y1="12" x2="23" y2="12"></line>
                    <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
                    <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
                  </svg>
                </button>
              </div>
            </div>

            <!-- Stats Bar -->
            <div class="stats-bar" id="stats-bar">
              <div class="stat-card">
                <span class="stat-label">Running</span>
                <span class="stat-value running" id="running-count">-</span>
              </div>
              <div class="stat-card">
                <span class="stat-label">Idle</span>
                <span class="stat-value idle" id="idle-count">-</span>
              </div>
              <div class="stat-card">
                <span class="stat-label">Completed</span>
                <span class="stat-value completed" id="completed-count">-</span>
              </div>
              <div class="stat-card">
                <span class="stat-label">Pending</span>
                <span class="stat-value pending" id="pending-count">-</span>
              </div>
              <div class="stat-card">
                <span class="stat-label">Failed</span>
                <span class="stat-value failed" id="failed-count">-</span>
              </div>
            </div>

            <!-- Overall Progress Section -->
            <section class="progress-section">
              <div class="progress-header">
                <h2 class="progress-title">Overall Progress</h2>
                <span class="progress-percentage" id="overall-percentage">0%</span>
              </div>
              <div class="progress-bar-container">
                <div class="progress-bar-fill active" id="overall-progress" style="width: 0%;"></div>
              </div>
            </section>
          </div>
        </header>

        <!-- Main Content: Agents Container -->
        <main class="agents-container">
          <div class="agents-grid" id="agents-grid">
            <p class="empty-state">Loading agents...</p>
          </div>
        </main>
      </div>
    </div>

    <!-- Detail Panel (Sidebar) -->
    <aside class="detail-panel" id="detail-panel" aria-hidden="true">
      <div class="detail-panel-header">
        <div class="detail-panel-title">
          <h2 id="detail-title">Agent Details</h2>
          <p class="detail-panel-subtitle" id="detail-subtitle"></p>
        </div>
        <button class="detail-panel-close" aria-label="Close detail panel" onclick="closeDetailPanel()">
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M15 5L5 15M5 5l10 10"/>
          </svg>
        </button>
      </div>

      <div class="detail-panel-content" id="detail-content">
        <!-- Populated by JavaScript -->
      </div>
    </aside>

    <!-- Overlay (for mobile) -->
    <div class="overlay" onclick="closeDetailPanel()"></div>
  </div>

  <!-- Connection Status Indicator -->
  <div class="connection-status" id="connection-status">
    <span class="status-dot"></span>
    <span id="connection-text">Connecting...</span>
  </div>

  <script>
    // Dashboard State
    let swarmData = null;
    let selectedAgent = null;
    let startTime = null;
    let lastFetchTime = null;
    let connectionOk = false;

    // Theme Toggle
    const themeToggle = document.getElementById('theme-toggle');
    const html = document.documentElement;

    function initTheme() {
      const savedTheme = localStorage.getItem('theme');
      const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
      const theme = savedTheme || (prefersDark ? 'dark' : 'light');
      html.setAttribute('data-theme', theme);
      updateThemeIcon(theme);
    }

    function updateThemeIcon(theme) {
      const icon = themeToggle.querySelector('svg');
      if (theme === 'dark') {
        icon.innerHTML = `
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
        `;
      } else {
        icon.innerHTML = `
          <circle cx="12" cy="12" r="5"></circle>
          <line x1="12" y1="1" x2="12" y2="3"></line>
          <line x1="12" y1="21" x2="12" y2="23"></line>
          <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
          <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
          <line x1="1" y1="12" x2="3" y2="12"></line>
          <line x1="21" y1="12" x2="23" y2="12"></line>
          <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
          <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
        `;
      }
    }

    themeToggle.addEventListener('click', () => {
      const currentTheme = html.getAttribute('data-theme');
      const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
      html.setAttribute('data-theme', newTheme);
      localStorage.setItem('theme', newTheme);
      updateThemeIcon(newTheme);
    });

    // Remove no-transition class after page load
    window.addEventListener('DOMContentLoaded', () => {
      requestAnimationFrame(() => {
        document.body.classList.remove('no-theme-transition');
      });
    });

    // Format time elapsed
    function formatElapsed(startTimeStr) {
      if (!startTimeStr) return '--:--:--';
      const start = new Date(startTimeStr);
      const now = new Date();
      const diff = Math.floor((now - start) / 1000);

      const hours = Math.floor(diff / 3600);
      const minutes = Math.floor((diff % 3600) / 60);
      const seconds = diff % 60;

      return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }

    // Update connection status
    function updateConnectionStatus(connected) {
      const statusEl = document.getElementById('connection-status');
      const textEl = document.getElementById('connection-text');

      if (connected) {
        statusEl.classList.add('connected');
        statusEl.classList.remove('disconnected');
        textEl.textContent = 'Connected';
      } else {
        statusEl.classList.remove('connected');
        statusEl.classList.add('disconnected');
        textEl.textContent = 'Disconnected';
      }
      connectionOk = connected;
    }

    // Fetch status from API
    async function fetchStatus() {
      try {
        const response = await fetch('/api/status');
        swarmData = await response.json();
        updateDashboard(swarmData);
        updateConnectionStatus(true);

        if (selectedAgent) {
          await fetchAgentDetails(selectedAgent);
        }
      } catch (error) {
        console.error('Error fetching status:', error);
        updateConnectionStatus(false);
      }
    }

    // Update dashboard with new data
    function updateDashboard(data) {
      // Update header
      document.getElementById('swarm-name').textContent = data.swarm_name || 'Agent Swarm';
      document.getElementById('elapsed-time').textContent = formatElapsed(data.start_time);
      document.getElementById('last-updated').textContent = 'Just now';

      // Update stats
      document.getElementById('running-count').textContent = data.running_count || 0;
      document.getElementById('idle-count').textContent = data.idle_count || 0;
      document.getElementById('completed-count').textContent = data.completed_count || 0;
      document.getElementById('pending-count').textContent = data.pending_count || 0;
      document.getElementById('failed-count').textContent = data.failed_count || 0;

      // Update progress
      const progress = data.overall_progress || 0;
      document.getElementById('overall-percentage').textContent = Math.round(progress) + '%';
      const progressBar = document.getElementById('overall-progress');
      progressBar.style.width = progress + '%';

      if (progress >= 100) {
        progressBar.classList.add('complete');
        progressBar.classList.remove('active');
        document.getElementById('overall-percentage').classList.add('complete');
        document.getElementById('pulse-indicator').classList.add('completed');
      } else {
        progressBar.classList.remove('complete');
        progressBar.classList.add('active');
        document.getElementById('overall-percentage').classList.remove('complete');
        document.getElementById('pulse-indicator').classList.remove('completed');
      }

      // Update agents grid
      const grid = document.getElementById('agents-grid');
      grid.innerHTML = '';

      if (!data.agents || Object.keys(data.agents).length === 0) {
        grid.innerHTML = '<p class="empty-state">No agents found</p>';
        return;
      }

      // Sort agents by wave then name
      const sorted = Object.entries(data.agents).sort((a, b) => {
        if (a[1].wave !== b[1].wave) return (a[1].wave || 1) - (b[1].wave || 1);
        return a[0].localeCompare(b[0]);
      });

      for (const [agentId, agent] of sorted) {
        const card = createAgentCard(agentId, agent);
        grid.appendChild(card);
      }
    }

    // Create agent card element
    function createAgentCard(agentId, agent) {
      const card = document.createElement('div');
      card.className = `agent-card ${agent.status}${selectedAgent === agentId ? ' selected' : ''}`;
      card.onclick = () => selectAgent(agentId);

      // Tool badges
      const toolBadges = Object.entries(agent.tools_used || {})
        .slice(0, 5)
        .map(([tool, count]) => `<span class="tool-badge">${tool}: ${count}</span>`)
        .join('');

      // Last activity
      const lastActivityClass = agent.is_idle ? 'stale' : '';
      const lastActivityText = agent.last_activity_ago || 'No activity';

      card.innerHTML = `
        <div class="agent-card__header">
          <span class="agent-card__role">${escapeHtml(agent.role)}</span>
          <span class="status-badge ${agent.status}">${agent.status}</span>
        </div>
        <div class="agent-card__last-activity ${lastActivityClass}">Last activity: ${lastActivityText}</div>
        <div class="agent-card__progress">
          <div class="agent-card__progress-fill ${agent.status}" style="width: ${agent.progress || 0}%"></div>
        </div>
        <div class="agent-card__meta">
          <span>${agent.activity || 'Waiting...'}</span>
          <span>${agent.progress || 0}%</span>
        </div>
        ${toolBadges ? `<div class="agent-card__tools">${toolBadges}</div>` : ''}
      `;

      return card;
    }

    // Select an agent to view details
    async function selectAgent(agentId) {
      selectedAgent = agentId;
      document.getElementById('app').classList.add('detail-open');
      document.getElementById('detail-panel').classList.add('open');
      document.getElementById('detail-panel').setAttribute('aria-hidden', 'false');

      await fetchAgentDetails(agentId);

      // Update card selection
      document.querySelectorAll('.agent-card').forEach(card => {
        card.classList.remove('selected');
      });
      event.currentTarget?.classList.add('selected');
    }

    // Fetch agent details from API
    async function fetchAgentDetails(agentId) {
      try {
        const response = await fetch(`/api/agent/${agentId}`);
        const details = await response.json();
        renderAgentDetails(agentId, details);
      } catch (error) {
        console.error('Error fetching agent details:', error);
      }
    }

    // Render agent details in panel
    function renderAgentDetails(agentId, details) {
      document.getElementById('detail-title').textContent = details.role || agentId;
      document.getElementById('detail-subtitle').textContent = agentId;

      const content = document.getElementById('detail-content');

      // Tool stats
      const toolsHtml = Object.entries(details.tools_used || {})
        .map(([tool, count]) => `
          <div class="tool-stat">
            <span class="tool-name">${tool}</span>
            <span class="tool-count">${count}</span>
          </div>
        `).join('') || '<p style="color: var(--color-text-secondary)">No tools used yet</p>';

      // Files
      const filesHtml = (details.files_created || [])
        .map(file => `
          <div class="file-item">
            <span class="file-icon">&#128196;</span>
            <span>${escapeHtml(file)}</span>
          </div>
        `).join('') || '<p style="color: var(--color-text-secondary); padding: var(--space-3);">No files created yet</p>';

      // Live events
      const eventsHtml = (details.live_events || [])
        .slice(-50)
        .reverse()
        .map(event => {
          const iconClass = event.type === 'tool' ? 'tool' :
                           event.type === 'thinking' ? 'thinking' : 'result';
          const icon = event.type === 'tool' ? '&#9889;' :
                      event.type === 'thinking' ? '&#128173;' : '&#10003;';

          let contentHtml = '';
          if (event.type === 'tool') {
            contentHtml = `
              <span class="activity-tool">${escapeHtml(event.tool || '')}</span>
              <div class="activity-text">${escapeHtml(event.content || '')}</div>
            `;
          } else {
            contentHtml = `<div class="activity-text">${escapeHtml(event.content || '')}</div>`;
          }

          return `
            <div class="activity-item">
              <div class="activity-icon ${iconClass}">${icon}</div>
              <div class="activity-content">${contentHtml}</div>
            </div>
          `;
        }).join('') || '<p style="color: var(--color-text-secondary); padding: var(--space-3);">No activity yet</p>';

      const lastActivityClass = details.is_idle ? 'stale' : '';

      content.innerHTML = `
        <div class="detail-section">
          <h3 class="detail-section-title">Status</h3>
          <div class="detail-info-grid">
            <div class="detail-info-item">
              <div class="detail-info-label">Status</div>
              <div class="detail-info-value">${details.status || 'Unknown'}</div>
            </div>
            <div class="detail-info-item">
              <div class="detail-info-label">Progress</div>
              <div class="detail-info-value">${details.progress || 0}%</div>
            </div>
            <div class="detail-info-item">
              <div class="detail-info-label">Wave</div>
              <div class="detail-info-value">${details.wave || 1}</div>
            </div>
            <div class="detail-info-item">
              <div class="detail-info-label">Events</div>
              <div class="detail-info-value">${details.total_events || 0}</div>
            </div>
            <div class="detail-info-item full-width">
              <div class="detail-info-label">Last Activity</div>
              <div class="detail-info-value ${lastActivityClass}">${details.last_activity_ago || 'Never'}</div>
            </div>
          </div>
        </div>

        <div class="detail-section">
          <h3 class="detail-section-title">Mission</h3>
          <p style="color: var(--color-text-secondary); padding: var(--space-3); background: var(--color-bg-secondary); border-radius: var(--radius-lg);">
            ${escapeHtml(details.mission || 'No mission specified')}
          </p>
        </div>

        <div class="detail-section">
          <h3 class="detail-section-title">Tools Used</h3>
          <div class="detail-tools-grid">${toolsHtml}</div>
        </div>

        <div class="detail-section">
          <h3 class="detail-section-title">Files Created</h3>
          <div class="files-list">${filesHtml}</div>
        </div>

        <div class="detail-section">
          <h3 class="detail-section-title">Live Activity Feed</h3>
          <div class="activity-feed">${eventsHtml}</div>
        </div>
      `;
    }

    // Close detail panel
    function closeDetailPanel() {
      selectedAgent = null;
      document.getElementById('app').classList.remove('detail-open');
      document.getElementById('detail-panel').classList.remove('open');
      document.getElementById('detail-panel').setAttribute('aria-hidden', 'true');

      document.querySelectorAll('.agent-card').forEach(card => {
        card.classList.remove('selected');
      });
    }

    // Escape HTML to prevent XSS
    function escapeHtml(text) {
      if (!text) return '';
      const div = document.createElement('div');
      div.textContent = text;
      return div.innerHTML;
    }

    // Initialize
    initTheme();
    fetchStatus();
    setInterval(fetchStatus, 2000);
  </script>
</body>
</html>
'''

# =============================================================================
# File Position Tracking (V6 Improvement)
# =============================================================================

class FilePositionTracker:
    """Tracks file positions for incremental reading."""

    def __init__(self):
        self._positions: Dict[str, int] = {}
        self._sizes: Dict[str, int] = {}
        self._mtimes: Dict[str, float] = {}

    def get_new_content(self, filepath: str) -> Optional[str]:
        if not os.path.exists(filepath):
            return None
        try:
            stat = os.stat(filepath)
            current_size = stat.st_size
            current_mtime = stat.st_mtime
            last_pos = self._positions.get(filepath, 0)
            last_size = self._sizes.get(filepath, 0)
            last_mtime = self._mtimes.get(filepath, 0)
            if current_size < last_size:
                last_pos = 0
            if current_mtime == last_mtime and current_size == last_size:
                return None
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                f.seek(last_pos)
                content = f.read()
                new_pos = f.tell()
            self._positions[filepath] = new_pos
            self._sizes[filepath] = current_size
            self._mtimes[filepath] = current_mtime
            return content
        except Exception as e:
            logger.error(f"Error reading new content from {filepath}: {e}")
            return None

    def reset(self, filepath: Optional[str] = None):
        if filepath:
            self._positions.pop(filepath, None)
            self._sizes.pop(filepath, None)
            self._mtimes.pop(filepath, None)
        else:
            self._positions.clear()
            self._sizes.clear()
            self._mtimes.clear()

file_tracker = FilePositionTracker()

# =============================================================================
# Bounded Memory Cache (V6 Improvement)
# =============================================================================

class BoundedParseCache:
    """LRU-style cache for parsed output results."""

    def __init__(self, max_size: int = MAX_CACHE_SIZE):
        self._cache: Dict[Tuple[str, float], Dict[str, Any]] = {}
        self._max_size = max_size

    def get(self, filepath: str, mtime: float) -> Optional[Dict[str, Any]]:
        return self._cache.get((filepath, mtime))

    def put(self, filepath: str, mtime: float, result: Dict[str, Any]):
        key = (filepath, mtime)
        if len(self._cache) >= self._max_size and key not in self._cache:
            oldest_key = min(self._cache.keys(), key=lambda k: k[1])
            del self._cache[oldest_key]
        self._cache[key] = result

    def invalidate(self, filepath: Optional[str] = None):
        if filepath:
            keys_to_remove = [k for k in self._cache.keys() if k[0] == filepath]
            for key in keys_to_remove:
                del self._cache[key]
        else:
            self._cache.clear()

    @property
    def size(self) -> int:
        return len(self._cache)

parse_cache = BoundedParseCache()

# =============================================================================
# Line-by-Line JSON Parser (V6 Improvement - replaces regex)
# =============================================================================

def parse_json_lines(content: str) -> List[Dict[str, Any]]:
    """Parse content as newline-delimited JSON."""
    events = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events

def extract_tool_usage(events: List[Dict[str, Any]]) -> Dict[str, int]:
    """Extract tool usage statistics from parsed events."""
    tools_used = {}
    for event in events:
        if 'name' in event:
            tool_name = event['name']
            tools_used[tool_name] = tools_used.get(tool_name, 0) + 1
        if event.get('type') == 'assistant' and 'message' in event:
            msg = event['message']
            if 'content' in msg and isinstance(msg['content'], list):
                for item in msg['content']:
                    if isinstance(item, dict) and item.get('type') == 'tool_use':
                        tool_name = item.get('name', 'unknown')
                        tools_used[tool_name] = tools_used.get(tool_name, 0) + 1
    return tools_used

def extract_live_events(events: List[Dict[str, Any]], max_events: int = MAX_LIVE_EVENTS) -> List[Dict[str, Any]]:
    """Extract live events with timestamp preservation."""
    live_events = []
    for event in events[-max_events:]:
        live_event = {
            'type': event.get('type', 'unknown'),
            'tool': event.get('name', ''),
            'content': str(event.get('content', ''))[:MAX_CONTENT_LENGTH],
            'timestamp': event.get('timestamp'),
            'uuid': event.get('uuid')
        }
        if event.get('type') == 'assistant' and 'message' in event:
            msg = event['message']
            if 'content' in msg and isinstance(msg['content'], list):
                for item in msg['content']:
                    if isinstance(item, dict):
                        if item.get('type') == 'tool_use':
                            live_events.append({
                                'type': 'tool_use',
                                'tool': item.get('name', ''),
                                'content': str(item.get('input', ''))[:MAX_CONTENT_LENGTH],
                                'timestamp': event.get('timestamp'),
                                'uuid': item.get('id')
                            })
                        elif item.get('type') == 'text':
                            live_events.append({
                                'type': 'text',
                                'tool': '',
                                'content': str(item.get('text', ''))[:MAX_CONTENT_LENGTH],
                                'timestamp': event.get('timestamp'),
                                'uuid': event.get('uuid')
                            })
        else:
            live_events.append(live_event)
    return live_events[-max_events:]

def extract_files_created(events: List[Dict[str, Any]], max_files: int = 20) -> List[str]:
    """Extract list of files created from events."""
    files = set()
    for event in events:
        if event.get('name') in ('Write', 'Edit', 'NotebookEdit'):
            input_data = event.get('input', {})
            if isinstance(input_data, dict):
                filepath = input_data.get('file_path') or input_data.get('notebook_path')
                if filepath:
                    files.add(filepath)
        if event.get('type') == 'assistant' and 'message' in event:
            msg = event['message']
            if 'content' in msg and isinstance(msg['content'], list):
                for item in msg['content']:
                    if isinstance(item, dict) and item.get('type') == 'tool_use':
                        if item.get('name') in ('Write', 'Edit', 'NotebookEdit'):
                            input_data = item.get('input', {})
                            if isinstance(input_data, dict):
                                filepath = input_data.get('file_path') or input_data.get('notebook_path')
                                if filepath:
                                    files.add(filepath)
    return list(files)[:max_files]

# =============================================================================
# Helper Functions
# =============================================================================

def read_json_file(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return None

def get_file_mtime(filepath):
    try:
        if os.path.islink(filepath):
            real_path = os.path.realpath(filepath)
            if os.path.exists(real_path):
                return datetime.fromtimestamp(os.path.getmtime(real_path), tz=timezone.utc)
        if os.path.exists(filepath):
            return datetime.fromtimestamp(os.path.getmtime(filepath), tz=timezone.utc)
    except:
        pass
    return None

def format_time_ago(dt):
    if not dt:
        return "Unknown"
    now = datetime.now(timezone.utc)
    diff = now - dt
    seconds = int(diff.total_seconds())
    if seconds < 0:
        return "Just now"
    elif seconds < 60:
        return f"{seconds}s ago"
    elif seconds < 3600:
        return f"{seconds // 60}m ago"
    elif seconds < 86400:
        return f"{seconds // 3600}h ago"
    else:
        return f"{seconds // 86400}d ago"

# =============================================================================
# Main Parser Function (V6 - uses line-by-line JSON)
# =============================================================================

def parse_agent_output(output_file, use_cache=True):
    """Parse agent output file with V6 improvements."""
    result = {
        'tools_used': {},
        'last_activity': None,
        'activity': 'Working...',
        'progress': 0,
        'is_complete': False,
        'total_events': 0,
        'files_created': [],
        'live_events': []
    }

    if not output_file or not os.path.exists(output_file):
        return result

    try:
        mtime = os.path.getmtime(output_file)
        result['last_activity'] = datetime.fromtimestamp(mtime, tz=timezone.utc)

        # Check cache
        if use_cache:
            cached = parse_cache.get(output_file, mtime)
            if cached is not None:
                return cached

        with open(output_file, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        if not content:
            return result

        # Check completion markers
        for marker in COMPLETION_MARKERS:
            if marker in content:
                result['is_complete'] = True
                result['progress'] = 100
                break

        # Parse JSON lines (V6 improvement)
        events = parse_json_lines(content)
        result['tools_used'] = extract_tool_usage(events)
        result['total_events'] = len(events)

        # Get activity text
        lines = content.strip().split('\n')
        if lines:
            for line in reversed(lines[-10:]):
                if len(line) > 10 and not line.startswith('{'):
                    result['activity'] = line[:100] + ('...' if len(line) > 100 else '')
                    break

        # Estimate progress
        if not result['is_complete']:
            total_tools = sum(result['tools_used'].values())
            result['progress'] = min(95, total_tools * 5)

        # Extract files and live events
        result['files_created'] = extract_files_created(events)
        result['live_events'] = extract_live_events(events)

        # Cache result
        if use_cache:
            parse_cache.put(output_file, mtime, result)

        return result

    except Exception as e:
        logger.error(f"Error parsing output: {e}")
        return result

# =============================================================================
# Swarm Status
# =============================================================================

def get_swarm_status():
    """Get current status of all agents in the swarm."""
    config_path = os.path.join(SWARM_DIR, 'swarm-config.json')
    config = read_json_file(config_path)

    agents = {}

    if config and 'agents' in config:
        for agent_id, agent_config in config['agents'].items():
            agent_dir = os.path.join(SWARM_DIR, agent_id)
            status_file = os.path.join(agent_dir, 'status.json')
            agent_status = read_json_file(status_file)

            output_file = None
            task_id = agent_config.get('task_id')
            if task_id:
                output_file = os.path.join(TASK_DIR, f'{task_id}.output')
            else:
                pattern = os.path.join(TASK_DIR, '*.output')
                for f in glob.glob(pattern):
                    output_file = f
                    break

            parsed = parse_agent_output(output_file)

            if agent_status and agent_status.get('status') == 'completed':
                status = 'completed'
                progress = 100
            elif parsed['is_complete']:
                status = 'completed'
                progress = 100
            elif parsed['last_activity']:
                now = datetime.now(timezone.utc)
                seconds_idle = (now - parsed['last_activity']).total_seconds()
                if seconds_idle > COMPLETION_THRESHOLD_SECONDS:
                    status = 'completed'
                    progress = 100
                elif seconds_idle > IDLE_THRESHOLD_SECONDS:
                    status = 'idle'
                    progress = parsed['progress']
                else:
                    status = 'running'
                    progress = parsed['progress']
            else:
                status = 'pending'
                progress = 0

            agents[agent_id] = {
                'role': agent_config.get('role', agent_id),
                'status': status,
                'progress': progress,
                'wave': agent_config.get('wave', 1),
                'mission': agent_config.get('mission', ''),
                'activity': parsed['activity'],
                'tools_used': parsed['tools_used'],
                'last_activity_ago': format_time_ago(parsed['last_activity']) if parsed['last_activity'] else 'Never',
                'is_idle': status == 'idle',
                'total_events': parsed['total_events'],
                'files_created': parsed['files_created'],
                'live_events': parsed['live_events']
            }

    running = sum(1 for a in agents.values() if a['status'] == 'running')
    completed = sum(1 for a in agents.values() if a['status'] == 'completed')
    pending = sum(1 for a in agents.values() if a['status'] == 'pending')
    failed = sum(1 for a in agents.values() if a['status'] == 'failed')
    idle = sum(1 for a in agents.values() if a['status'] == 'idle')

    total = len(agents) or 1
    overall_progress = sum(a['progress'] for a in agents.values()) / total

    return {
        'swarm_name': config.get('swarm_name', SWARM_NAME) if config else SWARM_NAME,
        'start_time': config.get('start_time', SERVER_START_TIME) if config else SERVER_START_TIME,
        'agents': agents,
        'running_count': running,
        'completed_count': completed,
        'pending_count': pending,
        'failed_count': failed,
        'idle_count': idle,
        'overall_progress': overall_progress
    }

# =============================================================================
# HTTP Handler
# =============================================================================

class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def send_html(self, html, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode())

    def do_GET(self):
        path = urlparse(self.path).path

        if path == '/' or path == '/index.html':
            self.send_html(DASHBOARD_HTML)
        elif path == '/api/status':
            self.send_json(get_swarm_status())
        elif path.startswith('/api/agent/'):
            agent_id = path.replace('/api/agent/', '')
            status = get_swarm_status()
            if agent_id in status['agents']:
                self.send_json(status['agents'][agent_id])
            else:
                self.send_json({'error': 'Agent not found'}, 404)
        elif path == '/health':
            self.send_json({'status': 'ok', 'version': 'v6'})
        else:
            self.send_response(404)
            self.end_headers()

# =============================================================================
# Server Entry Point
# =============================================================================

def run_server(port):
    server = HTTPServer(('', port), DashboardHandler)
    logger.info(f"Dashboard server v6 running on port {port}")
    logger.info(f"SWARM_DIR: {SWARM_DIR}")
    logger.info(f"TASK_DIR: {TASK_DIR}")

    def signal_handler(sig, frame):
        logger.info("Shutting down...")
        server.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    server.serve_forever()

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    run_server(port)
