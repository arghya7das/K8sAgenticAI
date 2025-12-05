"""Observability tools for monitoring Kubernetes clusters"""

import json
import requests
from typing import Dict, List, Any, Optional
from kubernetes import client, config
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from agent.config import PROMETHEUS_URL, LOKI_URL, TOOL_TIMEOUT


class GetPodLogsInput(BaseModel):
    pod_name: str = Field(description="Name of the pod")
    namespace: str = Field(default="default", description="Namespace of the pod")
    lines: int = Field(default=100, description="Number of log lines to retrieve")


class GetPodLogsTool(BaseTool):
    name = "get_pod_logs"
    description = "Retrieve logs from a Kubernetes pod"
    args_schema = GetPodLogsInput
    
    def _run(self, pod_name: str, namespace: str = "default", lines: int = 100) -> str:
        try:
            config.load_incluster_config()
            v1 = client.CoreV1Api()
            
            logs = v1.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                tail_lines=lines
            )
            return logs
        except Exception as e:
            return f"Error retrieving logs: {str(e)}"


class GetEventsInput(BaseModel):
    namespace: str = Field(default="default", description="Namespace to get events from")
    field_selector: str = Field(default="", description="Field selector for filtering events")


class GetEventsTool(BaseTool):
    name = "get_events"
    description = "Get Kubernetes events for troubleshooting"
    args_schema = GetEventsInput
    
    def _run(self, namespace: str = "default", field_selector: str = "") -> str:
        try:
            config.load_incluster_config()
            v1 = client.CoreV1Api()
            
            events = v1.list_namespaced_event(
                namespace=namespace,
                field_selector=field_selector
            )
            
            event_list = []
            for event in events.items:
                event_list.append({
                    "type": event.type,
                    "reason": event.reason,
                    "message": event.message,
                    "object": f"{event.involved_object.kind}/{event.involved_object.name}",
                    "timestamp": str(event.first_timestamp)
                })
            
            return json.dumps(event_list, indent=2)
        except Exception as e:
            return f"Error retrieving events: {str(e)}"


class GetPodDescribeInput(BaseModel):
    pod_name: str = Field(description="Name of the pod to describe")
    namespace: str = Field(default="default", description="Namespace of the pod")


class GetPodDescribeTool(BaseTool):
    name = "get_pod_describe"
    description = "Get detailed information about a pod"
    args_schema = GetPodDescribeInput
    
    def _run(self, pod_name: str, namespace: str = "default") -> str:
        try:
            config.load_incluster_config()
            v1 = client.CoreV1Api()
            
            pod = v1.read_namespaced_pod(name=pod_name, namespace=namespace)
            
            pod_info = {
                "name": pod.metadata.name,
                "namespace": pod.metadata.namespace,
                "status": pod.status.phase,
                "node": pod.spec.node_name,
                "containers": [],
                "conditions": []
            }
            
            # Container statuses
            if pod.status.container_statuses:
                for container in pod.status.container_statuses:
                    container_info = {
                        "name": container.name,
                        "ready": container.ready,
                        "restart_count": container.restart_count,
                        "image": container.image
                    }
                    
                    if container.state.waiting:
                        container_info["state"] = "waiting"
                        container_info["reason"] = container.state.waiting.reason
                        container_info["message"] = container.state.waiting.message
                    elif container.state.running:
                        container_info["state"] = "running"
                    elif container.state.terminated:
                        container_info["state"] = "terminated"
                        container_info["exit_code"] = container.state.terminated.exit_code
                        container_info["reason"] = container.state.terminated.reason
                    
                    pod_info["containers"].append(container_info)
            
            # Pod conditions
            if pod.status.conditions:
                for condition in pod.status.conditions:
                    pod_info["conditions"].append({
                        "type": condition.type,
                        "status": condition.status,
                        "reason": condition.reason,
                        "message": condition.message
                    })
            
            return json.dumps(pod_info, indent=2)
        except Exception as e:
            return f"Error describing pod: {str(e)}"


class GetDeploymentsInput(BaseModel):
    namespace: str = Field(default="default", description="Namespace to list deployments from")


class GetDeploymentsTool(BaseTool):
    name = "get_deployments"
    description = "List deployments in a namespace"
    args_schema = GetDeploymentsInput
    
    def _run(self, namespace: str = "default") -> str:
        try:
            config.load_incluster_config()
            apps_v1 = client.AppsV1Api()
            
            deployments = apps_v1.list_namespaced_deployment(namespace=namespace)
            
            deployment_list = []
            for deployment in deployments.items:
                deployment_list.append({
                    "name": deployment.metadata.name,
                    "namespace": deployment.metadata.namespace,
                    "replicas": deployment.spec.replicas,
                    "ready_replicas": deployment.status.ready_replicas or 0,
                    "available_replicas": deployment.status.available_replicas or 0,
                    "image": deployment.spec.template.spec.containers[0].image if deployment.spec.template.spec.containers else "unknown"
                })
            
            return json.dumps(deployment_list, indent=2)
        except Exception as e:
            return f"Error listing deployments: {str(e)}"


class GetMetricsInput(BaseModel):
    query: str = Field(description="Prometheus query")
    time_range: str = Field(default="5m", description="Time range for the query")


class GetMetricsTool(BaseTool):
    name = "get_metrics"
    description = "Query Prometheus metrics"
    args_schema = GetMetricsInput
    
    def _run(self, query: str, time_range: str = "5m") -> str:
        try:
            response = requests.get(
                f"{PROMETHEUS_URL}/api/v1/query",
                params={"query": query},
                timeout=TOOL_TIMEOUT
            )
            response.raise_for_status()
            
            data = response.json()
            if data["status"] == "success":
                return json.dumps(data["data"]["result"], indent=2)
            else:
                return f"Prometheus query failed: {data.get('error', 'Unknown error')}"
        except Exception as e:
            return f"Error querying metrics: {str(e)}"


# Tool registry
OBSERVABILITY_TOOLS = [
    GetPodLogsTool(),
    GetEventsTool(),
    GetPodDescribeTool(),
    GetDeploymentsTool(),
    GetMetricsTool()
]