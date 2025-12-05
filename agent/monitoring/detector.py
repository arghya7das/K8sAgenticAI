"""Issue detection for Kubernetes clusters"""

import logging
from typing import List, Dict, Any
from kubernetes import client, config
from agent.config import ISSUE_PATTERNS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class IssueDetector:
    """Detects issues in Kubernetes clusters"""
    
    def __init__(self):
        try:
            config.load_incluster_config()
        except:
            try:
                config.load_kube_config()
            except Exception as e:
                logger.error(f"Failed to load Kubernetes config: {str(e)}")
        
        self.v1 = client.CoreV1Api()
        self.apps_v1 = client.AppsV1Api()
    
    def detect_issues(self, namespace: str = None) -> List[Dict[str, Any]]:
        """Detect various issues in the cluster"""
        issues = []
        
        # Get all namespaces if none specified
        namespaces = [namespace] if namespace else self._get_namespaces()
        
        for ns in namespaces:
            try:
                # Check pod issues
                pod_issues = self._check_pod_issues(ns)
                issues.extend(pod_issues)
                
                # Check deployment issues
                deployment_issues = self._check_deployment_issues(ns)
                issues.extend(deployment_issues)
                
                # Check node issues
                if not namespace:  # Only check nodes once
                    node_issues = self._check_node_issues()
                    issues.extend(node_issues)
                    
            except Exception as e:
                logger.error(f"Error checking namespace {ns}: {str(e)}")
        
        return issues
    
    def _get_namespaces(self) -> List[str]:
        """Get list of namespaces to monitor"""
        try:
            namespaces = self.v1.list_namespace()
            return [ns.metadata.name for ns in namespaces.items 
                   if not ns.metadata.name.startswith('kube-')]
        except Exception as e:
            logger.error(f"Error getting namespaces: {str(e)}")
            return ["default"]
    
    def _check_pod_issues(self, namespace: str) -> List[Dict[str, Any]]:
        """Check for pod-related issues"""
        issues = []
        
        try:
            pods = self.v1.list_namespaced_pod(namespace=namespace)
            
            for pod in pods.items:
                pod_name = pod.metadata.name
                pod_status = pod.status.phase
                
                # Check for problematic pod states
                if pod_status in ["Failed", "Pending"]:
                    issues.append({
                        "type": "pod_status",
                        "severity": "high" if pod_status == "Failed" else "medium",
                        "pod_name": pod_name,
                        "namespace": namespace,
                        "status": pod_status,
                        "message": f"Pod {pod_name} is in {pod_status} state"
                    })
                
                # Check container statuses
                if pod.status.container_statuses:
                    for container in pod.status.container_statuses:
                        if container.state.waiting:
                            reason = container.state.waiting.reason
                            if reason in ISSUE_PATTERNS:
                                issues.append({
                                    "type": "container_issue",
                                    "severity": ISSUE_PATTERNS[reason]["severity"],
                                    "pod_name": pod_name,
                                    "namespace": namespace,
                                    "container": container.name,
                                    "reason": reason,
                                    "message": container.state.waiting.message,
                                    "auto_fix": ISSUE_PATTERNS[reason]["auto_fix"]
                                })
                        
                        elif container.state.terminated:
                            if container.state.terminated.exit_code != 0:
                                issues.append({
                                    "type": "container_exit",
                                    "severity": "high",
                                    "pod_name": pod_name,
                                    "namespace": namespace,
                                    "container": container.name,
                                    "exit_code": container.state.terminated.exit_code,
                                    "reason": container.state.terminated.reason,
                                    "message": f"Container exited with code {container.state.terminated.exit_code}"
                                })
                        
                        # Check restart count
                        if container.restart_count > 5:
                            issues.append({
                                "type": "high_restart_count",
                                "severity": "medium",
                                "pod_name": pod_name,
                                "namespace": namespace,
                                "container": container.name,
                                "restart_count": container.restart_count,
                                "message": f"Container has restarted {container.restart_count} times"
                            })
                
        except Exception as e:
            logger.error(f"Error checking pods in {namespace}: {str(e)}")
        
        return issues
    
    def _check_deployment_issues(self, namespace: str) -> List[Dict[str, Any]]:
        """Check for deployment-related issues"""
        issues = []
        
        try:
            deployments = self.apps_v1.list_namespaced_deployment(namespace=namespace)
            
            for deployment in deployments.items:
                name = deployment.metadata.name
                desired = deployment.spec.replicas or 0
                ready = deployment.status.ready_replicas or 0
                available = deployment.status.available_replicas or 0
                
                # Check if deployment is not fully available
                if ready < desired or available < desired:
                    issues.append({
                        "type": "deployment_not_ready",
                        "severity": "medium",
                        "deployment_name": name,
                        "namespace": namespace,
                        "desired_replicas": desired,
                        "ready_replicas": ready,
                        "available_replicas": available,
                        "message": f"Deployment {name} has {ready}/{desired} ready replicas"
                    })
                
                # Check deployment conditions
                if deployment.status.conditions:
                    for condition in deployment.status.conditions:
                        if condition.status == "False" and condition.type == "Available":
                            issues.append({
                                "type": "deployment_unavailable",
                                "severity": "high",
                                "deployment_name": name,
                                "namespace": namespace,
                                "condition": condition.type,
                                "reason": condition.reason,
                                "message": condition.message
                            })
                
        except Exception as e:
            logger.error(f"Error checking deployments in {namespace}: {str(e)}")
        
        return issues
    
    def _check_node_issues(self) -> List[Dict[str, Any]]:
        """Check for node-related issues"""
        issues = []
        
        try:
            nodes = self.v1.list_node()
            
            for node in nodes.items:
                node_name = node.metadata.name
                
                # Check node conditions
                if node.status.conditions:
                    for condition in node.status.conditions:
                        if condition.type == "Ready" and condition.status != "True":
                            issues.append({
                                "type": "node_not_ready",
                                "severity": "critical",
                                "node_name": node_name,
                                "condition": condition.type,
                                "status": condition.status,
                                "reason": condition.reason,
                                "message": condition.message
                            })
                        
                        elif condition.type in ["MemoryPressure", "DiskPressure", "PIDPressure"] and condition.status == "True":
                            issues.append({
                                "type": "node_pressure",
                                "severity": "high",
                                "node_name": node_name,
                                "pressure_type": condition.type,
                                "reason": condition.reason,
                                "message": condition.message
                            })
                
                # Check node capacity vs allocatable
                if node.status.capacity and node.status.allocatable:
                    capacity = node.status.capacity
                    allocatable = node.status.allocatable
                    
                    # Check memory usage (simplified)
                    if "memory" in capacity and "memory" in allocatable:
                        # This is a simplified check - in production you'd want to check actual usage
                        pass
                
        except Exception as e:
            logger.error(f"Error checking nodes: {str(e)}")
        
        return issues
    
    def check_events_for_issues(self, namespace: str = None, time_window: int = 300) -> List[Dict[str, Any]]:
        """Check recent events for issues"""
        issues = []
        
        try:
            if namespace:
                events = self.v1.list_namespaced_event(namespace=namespace)
            else:
                events = self.v1.list_event_for_all_namespaces()
            
            for event in events.items:
                if event.type == "Warning":
                    # Check if event is recent (within time window)
                    # This is simplified - you'd want proper time comparison
                    
                    issue_type = "event_warning"
                    severity = "medium"
                    
                    # Classify based on reason
                    if event.reason in ["FailedScheduling", "FailedMount"]:
                        severity = "high"
                    elif event.reason in ["Killing", "Preempting"]:
                        severity = "low"
                    
                    issues.append({
                        "type": issue_type,
                        "severity": severity,
                        "namespace": event.namespace,
                        "object_kind": event.involved_object.kind,
                        "object_name": event.involved_object.name,
                        "reason": event.reason,
                        "message": event.message,
                        "timestamp": str(event.first_timestamp)
                    })
        
        except Exception as e:
            logger.error(f"Error checking events: {str(e)}")
        
        return issues