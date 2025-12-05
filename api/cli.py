"""Command-line interface for the K8s AI Agent"""

import click
import json
import sys
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from agent.core.agent import K8sAIAgent

console = Console()
ai_agent = K8sAIAgent()


@click.group()
def cli():
    """Kubernetes AI Agent CLI - Intelligent cluster monitoring and auto-remediation"""
    pass


@cli.command()
@click.option('--query', '-q', help='Query to investigate')
@click.option('--namespace', '-n', default='default', help='Kubernetes namespace')
@click.option('--interactive', '-i', is_flag=True, help='Start interactive mode')
def investigate(query, namespace, interactive):
    """Investigate Kubernetes issues using AI"""
    
    if interactive:
        start_interactive_mode()
        return
    
    if not query:
        console.print("[red]Error: Query is required. Use --query or --interactive mode[/red]")
        sys.exit(1)
    
    console.print(f"🔍 [bold blue]Investigating:[/bold blue] {query}")
    console.print(f"📍 [dim]Namespace:[/dim] {namespace}")
    
    with console.status("[bold green]Analyzing cluster..."):
        result = ai_agent.investigate_issue(query, {"namespace": namespace})
    
    display_investigation_result(result)


@cli.command()
@click.option('--pod', '-p', required=True, help='Pod name to analyze')
@click.option('--namespace', '-n', default='default', help='Kubernetes namespace')
def analyze(pod, namespace):
    """Analyze a specific pod failure"""
    
    console.print(f"🔍 [bold blue]Analyzing pod:[/bold blue] {pod}")
    console.print(f"📍 [dim]Namespace:[/dim] {namespace}")
    
    with console.status("[bold green]Gathering pod data..."):
        result = ai_agent.analyze_pod_failure(pod, namespace)
    
    display_pod_analysis(result)


@cli.command()
@click.option('--namespace', '-n', help='Specific namespace to check')
def health(namespace):
    """Get cluster health summary"""
    
    console.print("🏥 [bold blue]Checking cluster health...[/bold blue]")
    
    with console.status("[bold green]Analyzing cluster status..."):
        if namespace:
            result = ai_agent.investigate_issue(f"Check health of namespace {namespace}")
        else:
            result = ai_agent.get_cluster_health()
    
    display_health_summary(result)


@cli.command()
@click.option('--namespace', '-n', help='Specific namespace to heal')
@click.option('--dry-run', is_flag=True, help='Show what would be done without executing')
def heal(namespace, dry_run):
    """Perform automatic cluster healing"""
    
    if dry_run:
        console.print("🧪 [bold yellow]DRY RUN MODE - No changes will be made[/bold yellow]")
    
    console.print("🔧 [bold blue]Starting auto-healing process...[/bold blue]")
    
    with console.status("[bold green]Detecting and fixing issues..."):
        if dry_run:
            # Just detect issues without fixing
            issues = ai_agent.issue_detector.detect_issues(namespace)
            result = {"status": "dry_run", "issues_detected": len(issues), "issues": issues}
        else:
            result = ai_agent.auto_heal_cluster()
    
    display_healing_result(result)


@cli.command()
@click.option('--namespace', '-n', help='Specific namespace to check')
def issues(namespace):
    """List current cluster issues"""
    
    console.print("🚨 [bold blue]Detecting cluster issues...[/bold blue]")
    
    with console.status("[bold green]Scanning cluster..."):
        issues = ai_agent.issue_detector.detect_issues(namespace)
    
    display_issues_list(issues)


def start_interactive_mode():
    """Start interactive chat mode"""
    console.print(Panel.fit(
        "[bold blue]🤖 Kubernetes AI Agent[/bold blue]\n"
        "[dim]Interactive Mode - Type 'exit' to quit[/dim]",
        border_style="blue"
    ))
    
    while True:
        try:
            query = console.input("\n[bold green]🤖 K8s AI Agent >[/bold green] ")
            
            if query.lower() in ['exit', 'quit', 'bye']:
                console.print("[dim]Goodbye! 👋[/dim]")
                break
            
            if not query.strip():
                continue
            
            console.print(f"\n🔍 [dim]Analyzing:[/dim] {query}")
            
            with console.status("[bold green]Processing..."):
                result = ai_agent.investigate_issue(query)
            
            display_investigation_result(result, compact=True)
            
        except KeyboardInterrupt:
            console.print("\n[dim]Goodbye! 👋[/dim]")
            break
        except Exception as e:
            console.print(f"[red]Error: {str(e)}[/red]")


def display_investigation_result(result, compact=False):
    """Display investigation results"""
    if result["status"] == "success":
        console.print("\n✅ [bold green]Investigation Complete[/bold green]")
        
        if not compact:
            console.print(Panel(
                result["response"],
                title="🧠 AI Analysis",
                border_style="green"
            ))
        else:
            console.print(f"\n💡 [bold]Response:[/bold]\n{result['response']}")
        
        if result.get("actions_taken"):
            console.print("\n🔧 [bold]Actions Taken:[/bold]")
            for action in result["actions_taken"]:
                console.print(f"  • {action}")
    else:
        console.print(f"\n❌ [bold red]Investigation Failed:[/bold red] {result.get('error', 'Unknown error')}")


def display_pod_analysis(result):
    """Display pod analysis results"""
    console.print("\n📊 [bold blue]Pod Analysis Results[/bold blue]")
    
    # Analysis summary
    analysis = result.get("analysis", {})
    console.print(Panel(
        f"[bold]Issue Type:[/bold] {analysis.get('issue_type', 'Unknown')}\n"
        f"[bold]Severity:[/bold] {analysis.get('severity', 'Unknown')}\n"
        f"[bold]Root Cause:[/bold] {analysis.get('root_cause', 'Unknown')}\n"
        f"[bold]Confidence:[/bold] {analysis.get('confidence', 0):.2f}",
        title="🔍 Analysis Summary",
        border_style="blue"
    ))
    
    # Recommendations
    recommendations = result.get("recommendations", [])
    if recommendations:
        console.print("\n💡 [bold]Recommendations:[/bold]")
        for i, rec in enumerate(recommendations, 1):
            safety = "🟢 Safe" if rec.get("safe", False) else "🔴 Requires Caution"
            console.print(f"  {i}. {rec.get('description', 'No description')} ({safety})")
    
    # Actions taken
    actions = result.get("actions_taken", [])
    if actions:
        console.print("\n🔧 [bold]Actions Taken:[/bold]")
        for action in actions:
            status_icon = "✅" if action.get("status") == "success" else "❌"
            console.print(f"  {status_icon} {action.get('action', 'Unknown action')}")


def display_health_summary(result):
    """Display cluster health summary"""
    console.print("\n🏥 [bold blue]Cluster Health Summary[/bold blue]")
    
    if result["status"] == "success":
        console.print(Panel(
            result["response"],
            title="📊 Health Report",
            border_style="green"
        ))
    else:
        console.print(f"❌ [bold red]Health check failed:[/bold red] {result.get('error', 'Unknown error')}")


def display_healing_result(result):
    """Display healing results"""
    console.print("\n🔧 [bold blue]Auto-Healing Results[/bold blue]")
    
    if result.get("status") == "dry_run":
        console.print(f"🧪 [bold yellow]DRY RUN - Found {result.get('issues_detected', 0)} issues[/bold yellow]")
        display_issues_list(result.get("issues", []))
    elif result.get("status") == "completed":
        console.print(f"✅ [bold green]Healing completed - Processed {result.get('issues_detected', 0)} issues[/bold green]")
        
        healing_results = result.get("healing_results", [])
        for heal_result in healing_results:
            pod_name = heal_result.get("pod_name", "Unknown")
            status = heal_result.get("status", "unknown")
            status_icon = "✅" if status == "success" else "❌"
            console.print(f"  {status_icon} {pod_name}: {status}")
    else:
        console.print(f"❌ [bold red]Healing failed:[/bold red] {result.get('error', 'Unknown error')}")


def display_issues_list(issues):
    """Display list of issues"""
    if not issues:
        console.print("✅ [bold green]No issues detected![/bold green]")
        return
    
    table = Table(title="🚨 Detected Issues")
    table.add_column("Type", style="cyan")
    table.add_column("Severity", style="magenta")
    table.add_column("Resource", style="green")
    table.add_column("Message", style="white")
    
    for issue in issues:
        severity_color = {
            "low": "green",
            "medium": "yellow", 
            "high": "red",
            "critical": "bold red"
        }.get(issue.get("severity", "medium"), "white")
        
        resource = f"{issue.get('namespace', 'unknown')}/{issue.get('pod_name', issue.get('deployment_name', issue.get('node_name', 'unknown')))}"
        
        table.add_row(
            issue.get("type", "unknown"),
            Text(issue.get("severity", "unknown"), style=severity_color),
            resource,
            issue.get("message", "No message")[:60] + "..." if len(issue.get("message", "")) > 60 else issue.get("message", "")
        )
    
    console.print(table)


if __name__ == "__main__":
    cli()