"""Main AI Agent for Kubernetes cluster management"""

import json
import logging
from typing import Dict, List, Any, Optional
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain.prompts import ChatPromptTemplate
from langchain.schema import HumanMessage, SystemMessage

from agent.core.llm import LLMManager
from agent.tools.observability import OBSERVABILITY_TOOLS
from agent.tools.remediation import REMEDIATION_TOOLS
from agent.monitoring.detector import IssueDetector
from agent.config import SYSTEM_PROMPT, AUTO_HEAL_ENABLED, SAFE_MODE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class K8sAIAgent:
    """Main Kubernetes AI Agent for monitoring and auto-remediation"""
    
    def __init__(self):
        self.llm_manager = LLMManager()
        self.issue_detector = IssueDetector()
        self.tools = OBSERVABILITY_TOOLS + REMEDIATION_TOOLS
        self.agent_executor = self._create_agent()
        
    def _create_agent(self) -> AgentExecutor:
        """Create the LangChain agent with tools"""
        prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPT),
            ("human", "{input}"),
            ("placeholder", "{agent_scratchpad}")
        ])
        
        agent = create_tool_calling_agent(
            llm=self.llm_manager.llm,
            tools=self.tools,
            prompt=prompt
        )
        
        return AgentExecutor(
            agent=agent,
            tools=self.tools,
            verbose=True,
            handle_parsing_errors=True
        )
    
    def investigate_issue(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Investigate a Kubernetes issue using AI"""
        logger.info(f"Investigating: {query}")
        
        try:
            # Run the agent
            result = self.agent_executor.invoke({
                "input": query,
                "context": context or {}
            })
            
            return {
                "status": "success",
                "query": query,
                "response": result["output"],
                "actions_taken": self._extract_actions(result)
            }
        except Exception as e:
            logger.error(f"Investigation failed: {str(e)}")
            return {
                "status": "error",
                "query": query,
                "error": str(e),
                "response": "Investigation failed. Please check logs for details."
            }
    
    def analyze_pod_failure(self, pod_name: str, namespace: str = "default") -> Dict[str, Any]:
        """Analyze a specific pod failure"""
        logger.info(f"Analyzing pod failure: {pod_name} in {namespace}")
        
        # Gather context
        context = self._gather_pod_context(pod_name, namespace)
        
        # Use LLM for analysis
        analysis = self.llm_manager.analyze_issue(context)
        
        # Get recommendations
        recommendations = self.llm_manager.recommend_actions(analysis)
        
        # Execute safe auto-remediation if enabled
        actions_taken = []
        if AUTO_HEAL_ENABLED:
            actions_taken = self._execute_safe_actions(recommendations, pod_name, namespace)
        
        return {
            "pod_name": pod_name,
            "namespace": namespace,
            "analysis": analysis,
            "recommendations": recommendations,
            "actions_taken": actions_taken,
            "context": context
        }
    
    def get_cluster_health(self) -> Dict[str, Any]:
        """Get overall cluster health summary"""
        logger.info("Analyzing cluster health")
        
        query = """
        Analyze the overall health of this Kubernetes cluster. 
        Check for:
        1. Failed or problematic pods
        2. Resource usage and constraints
        3. Recent events and issues
        4. Node status and capacity
        
        Provide a summary with recommendations.
        """
        
        return self.investigate_issue(query)
    
    def auto_heal_cluster(self) -> Dict[str, Any]:
        """Perform automatic cluster healing"""
        logger.info("Starting auto-heal process")
        
        if not AUTO_HEAL_ENABLED:
            return {
                "status": "disabled",
                "message": "Auto-healing is disabled"
            }
        
        # Detect issues
        issues = self.issue_detector.detect_issues()
        
        healing_results = []
        for issue in issues:
            try:
                result = self.analyze_pod_failure(
                    issue["pod_name"], 
                    issue["namespace"]
                )
                healing_results.append(result)
            except Exception as e:
                logger.error(f"Failed to heal {issue['pod_name']}: {str(e)}")
                healing_results.append({
                    "pod_name": issue["pod_name"],
                    "namespace": issue["namespace"],
                    "status": "failed",
                    "error": str(e)
                })
        
        return {
            "status": "completed",
            "issues_detected": len(issues),
            "healing_results": healing_results
        }
    
    def _gather_pod_context(self, pod_name: str, namespace: str) -> Dict[str, Any]:
        """Gather comprehensive context about a pod"""
        context = {
            "pod_name": pod_name,
            "namespace": namespace
        }
        
        try:
            # Get pod description
            describe_tool = next(tool for tool in self.tools if tool.name == "get_pod_describe")
            pod_info = describe_tool._run(pod_name, namespace)
            context["pod_info"] = json.loads(pod_info) if pod_info.startswith('{') else pod_info
            
            # Get pod logs
            logs_tool = next(tool for tool in self.tools if tool.name == "get_pod_logs")
            logs = logs_tool._run(pod_name, namespace, 50)
            context["logs"] = logs
            
            # Get events
            events_tool = next(tool for tool in self.tools if tool.name == "get_events")
            events = events_tool._run(namespace, f"involvedObject.name={pod_name}")
            context["events"] = json.loads(events) if events.startswith('[') else []
            
            # Get metrics if available
            metrics_tool = next(tool for tool in self.tools if tool.name == "get_metrics")
            cpu_query = f'rate(container_cpu_usage_seconds_total{{pod="{pod_name}"}}[5m])'
            memory_query = f'container_memory_usage_bytes{{pod="{pod_name}"}}'
            
            context["metrics"] = {
                "cpu": metrics_tool._run(cpu_query),
                "memory": metrics_tool._run(memory_query)
            }
            
        except Exception as e:
            logger.error(f"Error gathering context: {str(e)}")
            context["error"] = str(e)
        
        return context
    
    def _execute_safe_actions(self, recommendations: List[Dict[str, Any]], pod_name: str, namespace: str) -> List[Dict[str, Any]]:
        """Execute safe auto-remediation actions"""
        actions_taken = []
        
        for rec in recommendations:
            if not rec.get("safe", False):
                logger.info(f"Skipping unsafe action: {rec['action']}")
                continue
            
            if SAFE_MODE and rec.get("priority", 5) > 3:
                logger.info(f"Safe mode: Skipping low-priority action: {rec['action']}")
                continue
            
            try:
                action_name = rec["action"]
                parameters = rec.get("parameters", {})
                
                # Find and execute the tool
                tool = next((t for t in self.tools if t.name == action_name), None)
                if tool:
                    if action_name == "restart_pod":
                        result = tool._run(pod_name, namespace)
                    elif action_name == "scale_deployment":
                        # Need to find deployment name from pod
                        result = tool._run(parameters.get("deployment_name", pod_name), 
                                         parameters.get("replicas", 1), namespace)
                    else:
                        result = tool._run(**parameters)
                    
                    actions_taken.append({
                        "action": action_name,
                        "result": result,
                        "status": "success"
                    })
                    logger.info(f"Executed action {action_name}: {result}")
                else:
                    logger.warning(f"Tool not found: {action_name}")
                    
            except Exception as e:
                logger.error(f"Failed to execute action {rec['action']}: {str(e)}")
                actions_taken.append({
                    "action": rec["action"],
                    "error": str(e),
                    "status": "failed"
                })
        
        return actions_taken
    
    def _extract_actions(self, agent_result: Dict[str, Any]) -> List[str]:
        """Extract actions taken from agent result"""
        # This would parse the agent's intermediate steps to extract tool calls
        # For now, return empty list
        return []