"""LLM wrapper for open-source models"""

import json
import requests
from typing import Dict, List, Any, Optional
from langchain.llms.base import LLM
from langchain.callbacks.manager import CallbackManagerForLLMRun
from agent.config import LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE


class OllamaLLM(LLM):
    """Ollama LLM wrapper for open-source models"""
    
    model: str = LLM_MODEL
    base_url: str = LLM_BASE_URL
    temperature: float = LLM_TEMPERATURE
    
    @property
    def _llm_type(self) -> str:
        return "ollama"
    
    def _call(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        """Call the Ollama API"""
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": self.temperature,
                        "stop": stop or []
                    }
                },
                timeout=60
            )
            response.raise_for_status()
            return response.json()["response"]
        except Exception as e:
            return f"Error calling LLM: {str(e)}"


class LLMManager:
    """Manages LLM interactions for the K8s agent"""
    
    def __init__(self):
        self.llm = OllamaLLM()
    
    def analyze_issue(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze a Kubernetes issue using LLM"""
        prompt = self._build_analysis_prompt(context)
        response = self.llm(prompt)
        return self._parse_analysis_response(response)
    
    def recommend_actions(self, issue_analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Get recommended actions from LLM"""
        prompt = self._build_recommendation_prompt(issue_analysis)
        response = self.llm(prompt)
        return self._parse_recommendations(response)
    
    def _build_analysis_prompt(self, context: Dict[str, Any]) -> str:
        """Build analysis prompt from context"""
        prompt = f"""
Analyze this Kubernetes issue:

Pod Status: {context.get('pod_status', 'Unknown')}
Events: {json.dumps(context.get('events', []), indent=2)}
Logs: {context.get('logs', 'No logs available')}
Metrics: {json.dumps(context.get('metrics', {}), indent=2)}

Provide analysis in this JSON format:
{{
    "issue_type": "CrashLoopBackOff|ImagePullBackOff|OOMKilled|Pending|Other",
    "root_cause": "Brief description of root cause",
    "severity": "low|medium|high|critical",
    "explanation": "Detailed explanation of the issue",
    "confidence": 0.0-1.0
}}
"""
        return prompt
    
    def _build_recommendation_prompt(self, analysis: Dict[str, Any]) -> str:
        """Build recommendation prompt"""
        prompt = f"""
Based on this analysis:
{json.dumps(analysis, indent=2)}

Recommend actions in this JSON format:
{{
    "actions": [
        {{
            "action": "restart_pod|scale_deployment|patch_deployment|manual_intervention",
            "description": "What this action does",
            "safe": true|false,
            "parameters": {{}},
            "priority": 1-5
        }}
    ]
}}
"""
        return prompt
    
    def _parse_analysis_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM analysis response"""
        try:
            # Extract JSON from response
            start = response.find('{')
            end = response.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                return json.loads(json_str)
        except:
            pass
        
        # Fallback parsing
        return {
            "issue_type": "Other",
            "root_cause": "Unable to determine",
            "severity": "medium",
            "explanation": response,
            "confidence": 0.5
        }
    
    def _parse_recommendations(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM recommendations"""
        try:
            start = response.find('{')
            end = response.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                data = json.loads(json_str)
                return data.get("actions", [])
        except:
            pass
        
        return [{
            "action": "manual_intervention",
            "description": "Manual investigation required",
            "safe": True,
            "parameters": {},
            "priority": 3
        }]