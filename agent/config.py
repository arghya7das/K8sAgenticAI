"""Configuration settings for the K8s AI Agent"""

import os
from typing import Dict, Any

# LLM Configuration
LLM_MODEL = os.getenv("LLM_MODEL", "llama3")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))

# Kubernetes Configuration
KUBECONFIG_PATH = os.getenv("KUBECONFIG", None)
NAMESPACE = os.getenv("NAMESPACE", "default")

# Monitoring Configuration
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://prometheus:9090")
LOKI_URL = os.getenv("LOKI_URL", "http://loki:3100")

# Auto-remediation Settings
AUTO_HEAL_ENABLED = os.getenv("AUTO_HEAL_ENABLED", "true").lower() == "true"
SAFE_MODE = os.getenv("SAFE_MODE", "true").lower() == "true"
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))

# Agent Configuration
AGENT_NAME = "k8s-ai-agent"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Tool Configuration
TOOL_TIMEOUT = int(os.getenv("TOOL_TIMEOUT", "30"))

# System Prompts
SYSTEM_PROMPT = """You are a Kubernetes expert AI agent specialized in cluster monitoring, troubleshooting, and auto-remediation.

Your capabilities:
- Analyze Kubernetes events, logs, and metrics
- Identify root causes of issues
- Recommend and execute safe remediation actions
- Provide clear explanations of problems and solutions

Guidelines:
- Always prioritize cluster stability and safety
- Explain your reasoning clearly
- Only perform auto-remediation for safe, well-understood issues
- Ask for confirmation before destructive actions
- Provide actionable recommendations

Available tools:
- get_pod_logs: Retrieve pod logs
- get_events: Get Kubernetes events
- get_pod_describe: Describe pod details
- get_deployments: List deployments
- get_metrics: Query Prometheus metrics
- restart_pod: Restart a pod
- scale_deployment: Scale deployment replicas
- patch_deployment: Apply patches to deployments
"""

# Issue Detection Patterns
ISSUE_PATTERNS = {
    "CrashLoopBackOff": {
        "severity": "high",
        "auto_fix": True,
        "actions": ["restart_pod", "check_logs", "patch_config"]
    },
    "ImagePullBackOff": {
        "severity": "medium", 
        "auto_fix": True,
        "actions": ["check_image", "update_image_pull_policy"]
    },
    "OOMKilled": {
        "severity": "high",
        "auto_fix": True,
        "actions": ["increase_memory_limit", "analyze_usage"]
    },
    "Pending": {
        "severity": "medium",
        "auto_fix": False,
        "actions": ["check_resources", "check_node_selector"]
    }
}