"""Remediation tools for auto-healing Kubernetes clusters"""

import json
from typing import Dict, Any
from kubernetes import client, config
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from agent.config import SAFE_MODE, AUTO_HEAL_ENABLED


class RestartPodInput(BaseModel):
    pod_name: str = Field(description="Name of the pod to restart")
    namespace: str = Field(default="default", description="Namespace of the pod")


class RestartPodTool(BaseTool):
    name = "restart_pod"
    description = "Restart a Kubernetes pod by deleting it"
    args_schema = RestartPodInput
    
    def _run(self, pod_name: str, namespace: str = "default") -> str:
        if not AUTO_HEAL_ENABLED:
            return "Auto-healing is disabled. Manual intervention required."
        
        try:
            config.load_incluster_config()
            v1 = client.CoreV1Api()
            
            # Delete the pod (it will be recreated by the deployment/replicaset)
            v1.delete_namespaced_pod(name=pod_name, namespace=namespace)
            return f"Pod {pod_name} in namespace {namespace} has been restarted"
        except Exception as e:
            return f"Error restarting pod: {str(e)}"


class ScaleDeploymentInput(BaseModel):
    deployment_name: str = Field(description="Name of the deployment to scale")
    replicas: int = Field(description="Number of replicas to scale to")
    namespace: str = Field(default="default", description="Namespace of the deployment")


class ScaleDeploymentTool(BaseTool):
    name = "scale_deployment"
    description = "Scale a Kubernetes deployment"
    args_schema = ScaleDeploymentInput
    
    def _run(self, deployment_name: str, replicas: int, namespace: str = "default") -> str:
        if not AUTO_HEAL_ENABLED:
            return "Auto-healing is disabled. Manual intervention required."
        
        if SAFE_MODE and replicas > 10:
            return "Safe mode: Cannot scale to more than 10 replicas. Manual confirmation required."
        
        try:
            config.load_incluster_config()
            apps_v1 = client.AppsV1Api()
            
            # Update deployment replicas
            body = {"spec": {"replicas": replicas}}
            apps_v1.patch_namespaced_deployment_scale(
                name=deployment_name,
                namespace=namespace,
                body=body
            )
            return f"Deployment {deployment_name} scaled to {replicas} replicas"
        except Exception as e:
            return f"Error scaling deployment: {str(e)}"


class PatchDeploymentInput(BaseModel):
    deployment_name: str = Field(description="Name of the deployment to patch")
    patch: Dict[str, Any] = Field(description="JSON patch to apply")
    namespace: str = Field(default="default", description="Namespace of the deployment")


class PatchDeploymentTool(BaseTool):
    name = "patch_deployment"
    description = "Apply a patch to a Kubernetes deployment"
    args_schema = PatchDeploymentInput
    
    def _run(self, deployment_name: str, patch: Dict[str, Any], namespace: str = "default") -> str:
        if not AUTO_HEAL_ENABLED:
            return "Auto-healing is disabled. Manual intervention required."
        
        # Safety checks for common patches
        if SAFE_MODE:
            if "spec" in patch and "template" in patch["spec"]:
                template = patch["spec"]["template"]
                if "spec" in template and "containers" in template["spec"]:
                    for container in template["spec"]["containers"]:
                        if "resources" in container and "limits" in container["resources"]:
                            memory_limit = container["resources"]["limits"].get("memory", "")
                            if "Gi" in memory_limit and int(memory_limit.replace("Gi", "")) > 8:
                                return "Safe mode: Memory limit too high. Manual confirmation required."
        
        try:
            config.load_incluster_config()
            apps_v1 = client.AppsV1Api()
            
            apps_v1.patch_namespaced_deployment(
                name=deployment_name,
                namespace=namespace,
                body=patch
            )
            return f"Deployment {deployment_name} patched successfully"
        except Exception as e:
            return f"Error patching deployment: {str(e)}"


class RollbackDeploymentInput(BaseModel):
    deployment_name: str = Field(description="Name of the deployment to rollback")
    namespace: str = Field(default="default", description="Namespace of the deployment")


class RollbackDeploymentTool(BaseTool):
    name = "rollback_deployment"
    description = "Rollback a Kubernetes deployment to previous version"
    args_schema = RollbackDeploymentInput
    
    def _run(self, deployment_name: str, namespace: str = "default") -> str:
        if not AUTO_HEAL_ENABLED:
            return "Auto-healing is disabled. Manual intervention required."
        
        try:
            config.load_incluster_config()
            apps_v1 = client.AppsV1Api()
            
            # Get current deployment
            deployment = apps_v1.read_namespaced_deployment(
                name=deployment_name, 
                namespace=namespace
            )
            
            # Trigger rollback by updating deployment annotation
            if not deployment.metadata.annotations:
                deployment.metadata.annotations = {}
            
            deployment.metadata.annotations["deployment.kubernetes.io/revision"] = "rollback"
            
            apps_v1.patch_namespaced_deployment(
                name=deployment_name,
                namespace=namespace,
                body=deployment
            )
            return f"Deployment {deployment_name} rollback initiated"
        except Exception as e:
            return f"Error rolling back deployment: {str(e)}"


class DeletePodInput(BaseModel):
    pod_name: str = Field(description="Name of the pod to delete")
    namespace: str = Field(default="default", description="Namespace of the pod")
    force: bool = Field(default=False, description="Force delete the pod")


class DeletePodTool(BaseTool):
    name = "delete_pod"
    description = "Delete a Kubernetes pod"
    args_schema = DeletePodInput
    
    def _run(self, pod_name: str, namespace: str = "default", force: bool = False) -> str:
        if not AUTO_HEAL_ENABLED:
            return "Auto-healing is disabled. Manual intervention required."
        
        if SAFE_MODE and force:
            return "Safe mode: Force delete not allowed. Manual confirmation required."
        
        try:
            config.load_incluster_config()
            v1 = client.CoreV1Api()
            
            delete_options = client.V1DeleteOptions()
            if force:
                delete_options.grace_period_seconds = 0
            
            v1.delete_namespaced_pod(
                name=pod_name,
                namespace=namespace,
                body=delete_options
            )
            return f"Pod {pod_name} deleted successfully"
        except Exception as e:
            return f"Error deleting pod: {str(e)}"


class DrainNodeInput(BaseModel):
    node_name: str = Field(description="Name of the node to drain")
    ignore_daemonsets: bool = Field(default=True, description="Ignore DaemonSets during drain")


class DrainNodeTool(BaseTool):
    name = "drain_node"
    description = "Drain a Kubernetes node (requires manual confirmation)"
    args_schema = DrainNodeInput
    
    def _run(self, node_name: str, ignore_daemonsets: bool = True) -> str:
        # Node draining is always manual due to its destructive nature
        return f"Node draining requires manual intervention. Use: kubectl drain {node_name} --ignore-daemonsets={ignore_daemonsets}"


# Remediation tool registry
REMEDIATION_TOOLS = [
    RestartPodTool(),
    ScaleDeploymentTool(),
    PatchDeploymentTool(),
    RollbackDeploymentTool(),
    DeletePodTool(),
    DrainNodeTool()
]