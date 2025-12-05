"""Data collection from monitoring systems"""

import requests
import json
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from agent.config import PROMETHEUS_URL, LOKI_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MetricsCollector:
    """Collects metrics from Prometheus"""
    
    def __init__(self, prometheus_url: str = PROMETHEUS_URL):
        self.prometheus_url = prometheus_url
    
    def get_pod_cpu_usage(self, pod_name: str, namespace: str = "default", duration: str = "5m") -> Dict[str, Any]:
        """Get CPU usage for a pod"""
        query = f'rate(container_cpu_usage_seconds_total{{pod="{pod_name}", namespace="{namespace}"}}[{duration}])'
        return self._query_prometheus(query)
    
    def get_pod_memory_usage(self, pod_name: str, namespace: str = "default") -> Dict[str, Any]:
        """Get memory usage for a pod"""
        query = f'container_memory_usage_bytes{{pod="{pod_name}", namespace="{namespace}"}}'
        return self._query_prometheus(query)
    
    def get_node_metrics(self, node_name: str = None) -> Dict[str, Any]:
        """Get node-level metrics"""
        queries = {
            "cpu_usage": f'100 - (avg(rate(node_cpu_seconds_total{{mode="idle"}}[5m])) * 100)',
            "memory_usage": f'(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100',
            "disk_usage": f'100 - ((node_filesystem_avail_bytes{{mountpoint="/"}} / node_filesystem_size_bytes{{mountpoint="/"}}) * 100)'
        }
        
        if node_name:
            for key, query in queries.items():
                queries[key] = query + f'{{instance=~"{node_name}.*"}}'
        
        results = {}
        for metric, query in queries.items():
            results[metric] = self._query_prometheus(query)
        
        return results
    
    def get_cluster_overview(self) -> Dict[str, Any]:
        """Get cluster-wide metrics overview"""
        queries = {
            "total_pods": 'count(kube_pod_info)',
            "running_pods": 'count(kube_pod_status_phase{phase="Running"})',
            "failed_pods": 'count(kube_pod_status_phase{phase="Failed"})',
            "pending_pods": 'count(kube_pod_status_phase{phase="Pending"})',
            "total_nodes": 'count(kube_node_info)',
            "ready_nodes": 'count(kube_node_status_condition{condition="Ready", status="true"})',
            "cluster_cpu_usage": 'avg(100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100))',
            "cluster_memory_usage": 'avg((1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100)'
        }
        
        results = {}
        for metric, query in queries.items():
            results[metric] = self._query_prometheus(query)
        
        return results
    
    def _query_prometheus(self, query: str) -> Dict[str, Any]:
        """Execute Prometheus query"""
        try:
            response = requests.get(
                f"{self.prometheus_url}/api/v1/query",
                params={"query": query},
                timeout=30
            )
            response.raise_for_status()
            
            data = response.json()
            if data["status"] == "success":
                return {
                    "status": "success",
                    "query": query,
                    "result": data["data"]["result"]
                }
            else:
                return {
                    "status": "error",
                    "query": query,
                    "error": data.get("error", "Unknown error")
                }
        except Exception as e:
            logger.error(f"Prometheus query failed: {str(e)}")
            return {
                "status": "error",
                "query": query,
                "error": str(e)
            }


class LogsCollector:
    """Collects logs from Loki"""
    
    def __init__(self, loki_url: str = LOKI_URL):
        self.loki_url = loki_url
    
    def get_pod_logs(self, pod_name: str, namespace: str = "default", 
                    lines: int = 100, since: str = "1h") -> Dict[str, Any]:
        """Get logs for a specific pod from Loki"""
        query = f'{{namespace="{namespace}", pod="{pod_name}"}}'
        return self._query_loki(query, lines, since)
    
    def get_error_logs(self, namespace: str = "default", since: str = "1h") -> Dict[str, Any]:
        """Get error logs from namespace"""
        query = f'{{namespace="{namespace}"}} |~ "(?i)(error|exception|failed|fatal)"'
        return self._query_loki(query, 50, since)
    
    def get_application_logs(self, app_name: str, namespace: str = "default", 
                           since: str = "1h") -> Dict[str, Any]:
        """Get logs for a specific application"""
        query = f'{{namespace="{namespace}", app="{app_name}"}}'
        return self._query_loki(query, 100, since)
    
    def search_logs(self, search_term: str, namespace: str = "default", 
                   since: str = "1h") -> Dict[str, Any]:
        """Search logs for specific terms"""
        query = f'{{namespace="{namespace}"}} |~ "(?i){search_term}"'
        return self._query_loki(query, 50, since)
    
    def _query_loki(self, query: str, limit: int = 100, since: str = "1h") -> Dict[str, Any]:
        """Execute Loki query"""
        try:
            # Calculate time range
            end_time = datetime.now()
            if since.endswith('h'):
                hours = int(since[:-1])
                start_time = end_time - timedelta(hours=hours)
            elif since.endswith('m'):
                minutes = int(since[:-1])
                start_time = end_time - timedelta(minutes=minutes)
            else:
                start_time = end_time - timedelta(hours=1)
            
            params = {
                "query": query,
                "limit": limit,
                "start": int(start_time.timestamp() * 1000000000),  # nanoseconds
                "end": int(end_time.timestamp() * 1000000000)
            }
            
            response = requests.get(
                f"{self.loki_url}/loki/api/v1/query_range",
                params=params,
                timeout=30
            )
            response.raise_for_status()
            
            data = response.json()
            if data["status"] == "success":
                return {
                    "status": "success",
                    "query": query,
                    "result": data["data"]["result"]
                }
            else:
                return {
                    "status": "error",
                    "query": query,
                    "error": data.get("error", "Unknown error")
                }
        except Exception as e:
            logger.error(f"Loki query failed: {str(e)}")
            return {
                "status": "error",
                "query": query,
                "error": str(e)
            }


class DataCollector:
    """Main data collector that aggregates metrics and logs"""
    
    def __init__(self):
        self.metrics_collector = MetricsCollector()
        self.logs_collector = LogsCollector()
    
    def collect_pod_data(self, pod_name: str, namespace: str = "default") -> Dict[str, Any]:
        """Collect comprehensive data about a pod"""
        data = {
            "pod_name": pod_name,
            "namespace": namespace,
            "timestamp": datetime.now().isoformat()
        }
        
        # Collect metrics
        try:
            data["metrics"] = {
                "cpu": self.metrics_collector.get_pod_cpu_usage(pod_name, namespace),
                "memory": self.metrics_collector.get_pod_memory_usage(pod_name, namespace)
            }
        except Exception as e:
            logger.error(f"Failed to collect metrics for {pod_name}: {str(e)}")
            data["metrics_error"] = str(e)
        
        # Collect logs
        try:
            data["logs"] = self.logs_collector.get_pod_logs(pod_name, namespace)
            data["error_logs"] = self.logs_collector.get_error_logs(namespace)
        except Exception as e:
            logger.error(f"Failed to collect logs for {pod_name}: {str(e)}")
            data["logs_error"] = str(e)
        
        return data
    
    def collect_cluster_data(self) -> Dict[str, Any]:
        """Collect cluster-wide data"""
        data = {
            "timestamp": datetime.now().isoformat()
        }
        
        # Collect cluster metrics
        try:
            data["cluster_metrics"] = self.metrics_collector.get_cluster_overview()
            data["node_metrics"] = self.metrics_collector.get_node_metrics()
        except Exception as e:
            logger.error(f"Failed to collect cluster metrics: {str(e)}")
            data["metrics_error"] = str(e)
        
        # Collect recent error logs
        try:
            data["recent_errors"] = self.logs_collector.get_error_logs()
        except Exception as e:
            logger.error(f"Failed to collect error logs: {str(e)}")
            data["logs_error"] = str(e)
        
        return data