#!/usr/bin/env python3
"""
Command dispatcher for metamanager-plugin.

Routes /metamanager:* commands to appropriate handlers and returns formatted results.
"""

import sys
import json
import argparse
from typing import Dict, Any, List

# Add plugin directory to path
sys.path.insert(0, '/home/mikeb/.claude/plugins/marketplaces/local/plugins/metamanager-plugin')

from core.models import Graph, Task, TaskStatus
from core.dag_engine import DAGEngine
from core.conflict_rules import ConflictRules
from core.planning_engine import PlanningEngine
from core.graph_analysis import GraphAnalysis
from utils.supermemory_client import SupermemoryClient


class CommandDispatcher:
    """Dispatcher for metamanager commands."""

    def __init__(self):
        self.commands = {
            'analyze': self.handle_analyze,
            'plan': self.handle_plan,
            'resolve': self.handle_resolve,
            'visualize': self.handle_visualize,
            'delegate': self.handle_delegate,
        }

    def dispatch(self, command: str, args: List[str]) -> Dict[str, Any]:
        """
        Dispatch command to appropriate handler.

        Args:
            command: Command name (analyze, plan, resolve, visualize, delegate)
            args: Command arguments

        Returns:
            Command result dictionary
        """
        if command not in self.commands:
            return {
                "success": False,
                "error": f"Unknown command: {command}",
                "available_commands": list(self.commands.keys())
            }

        try:
            return self.commands[command](args)
        except Exception as e:
            return {
                "success": False,
                "error": f"Command failed: {str(e)}",
                "command": command
            }

    def _load_current_graph(self) -> Graph:
        """Load current task graph from supermemory or create empty."""
        graph = SupermemoryClient.load_graph("current")
        if not graph:
            graph = Graph(graph_id="current")
        return graph

    def handle_analyze(self, args: List[str]) -> Dict[str, Any]:
        """Handle /metamanager:analyze command."""
        parser = argparse.ArgumentParser(prog='analyze')
        parser.add_argument('--json', action='store_true', help='Output as JSON')
        parser.add_argument('--mermaid', action='store_true', help='Output as Mermaid')
        parsed = parser.parse_args(args)

        graph = self._load_current_graph()
        is_valid, errors = DAGEngine.validate_graph(graph)

        if not is_valid:
            return {
                "success": False,
                "error": "Graph validation failed",
                "validation_errors": errors
            }

        conflicts = ConflictRules.detect_all_conflicts(graph)
        critical_path = DAGEngine.get_critical_path(graph)
        sorted_tasks = DAGEngine.topological_sort(graph)

        # Enhanced analysis
        blocking_status = GraphAnalysis.compute_blocking_status(graph)
        chain_depths = GraphAnalysis.compute_chain_depths(graph)
        breadth = GraphAnalysis.compute_blocking_breadth(graph)
        parallelization = GraphAnalysis.analyze_parallelization_efficiency(graph)
        chains = GraphAnalysis.find_dependency_chains(graph)
        bottlenecks = GraphAnalysis.find_bottleneck_tasks(graph, threshold=2)

        analysis = {
            "success": True,
            "summary": {
                "total_tasks": len(graph.task_map),
                "completed": sum(1 for t in graph.task_map.values() if t.status == TaskStatus.COMPLETED),
                "in_progress": sum(1 for t in graph.task_map.values() if t.status == TaskStatus.IN_PROGRESS),
                "pending": sum(1 for t in graph.task_map.values() if t.status == TaskStatus.PENDING),
            },
            "conflicts": [
                {
                    "id": c.conflict_id,
                    "type": c.conflict_type.value,
                    "task_id": c.task_id,
                    "severity": c.severity.value,
                    "description": c.description
                }
                for c in conflicts
            ],
            "critical_path": critical_path,
            "task_order": sorted_tasks,
            # Enhanced metadata
            "task_metadata": {
                task_id: {
                    "name": graph.task_map[task_id].name,
                    "status": graph.task_map[task_id].status.value,
                    "blocking_status": blocking_status.get(task_id, "unknown"),
                    "chain_depth": chain_depths.get(task_id, 0),
                    "tasks_blocked_count": breadth.get(task_id, 0),
                    "is_bottleneck": any(tid == task_id for tid, _ in bottlenecks)
                }
                for task_id in graph.task_map.keys()
            },
            "parallelization_analysis": {
                "total_tasks": parallelization.get("total_tasks", 0),
                "parallelizable_groups": parallelization.get("parallelizable_groups", 0),
                "max_tasks_in_parallel": parallelization.get("max_tasks_in_parallel", 1),
                "longest_chain_depth": parallelization.get("longest_chain_depth", 0),
                "efficiency": round(parallelization.get("parallelization_efficiency", 1.0), 2),
                "recommendation": parallelization.get("recommendation", "")
            },
            "dependency_chains": [
                {
                    "length": len(chain),
                    "tasks": chain,
                    "task_names": [graph.task_map[tid].name for tid in chain if tid in graph.task_map]
                }
                for chain in chains
            ],
            "bottleneck_tasks": [
                {
                    "task_id": task_id,
                    "name": graph.task_map[task_id].name,
                    "blocks_count": count
                }
                for task_id, count in bottlenecks
            ]
        }

        if parsed.json:
            return analysis

        # Format as readable text
        output = ["# Task Analysis Report\n"]
        output.append(f"Total Tasks: {analysis['summary']['total_tasks']}")
        output.append(f"Completed: {analysis['summary']['completed']}")
        output.append(f"In Progress: {analysis['summary']['in_progress']}")
        output.append(f"Pending: {analysis['summary']['pending']}")

        if conflicts:
            output.append(f"\n## Conflicts ({len(conflicts)})")
            for conflict in analysis['conflicts']:
                output.append(f"- [{conflict['severity']}] {conflict['type']}: {conflict['description']}")

        if critical_path:
            output.append(f"\n## Critical Path ({len(critical_path)} tasks)")
            for task_id in critical_path:
                if task_id in graph.task_map:
                    output.append(f"- {graph.task_map[task_id].name}")

        analysis['formatted'] = "\n".join(output)
        return analysis

    def handle_plan(self, args: List[str]) -> Dict[str, Any]:
        """Handle /metamanager:plan command."""
        parser = argparse.ArgumentParser(prog='plan')
        parser.add_argument('--json', action='store_true', help='Output as JSON')
        parser.add_argument('--optimize', action='store_true', help='Generate optimizations')
        parsed = parser.parse_args(args)

        graph = self._load_current_graph()
        is_valid, errors = DAGEngine.validate_graph(graph)

        if not is_valid:
            return {
                "success": False,
                "error": "Graph validation failed",
                "validation_errors": errors
            }

        plan = PlanningEngine.create_execution_plan(graph)

        result = {
            "success": True,
            "plan": {
                "phases": len(plan.phases),
                "critical_path_length": len(plan.critical_path),
                "phases_detail": [
                    {
                        "phase": phase.phase_number,
                        "tasks": phase.tasks,
                        "can_parallelize": phase.can_parallelize
                    }
                    for phase in plan.phases
                ],
                "critical_path": plan.critical_path
            }
        }

        if parsed.json:
            return result

        # Format as readable text
        output = ["# Execution Plan\n"]
        output.append(f"Total Phases: {len(plan.phases)}")
        output.append(f"Critical Path: {len(plan.critical_path)} tasks\n")

        for phase in plan.phases:
            output.append(f"## Phase {phase.phase_number}")
            for task_id in phase.tasks:
                if task_id in graph.task_map:
                    output.append(f"- {graph.task_map[task_id].name}")
            output.append("")

        result['formatted'] = "\n".join(output)
        return result

    def handle_resolve(self, args: List[str]) -> Dict[str, Any]:
        """Handle /metamanager:resolve command."""
        parser = argparse.ArgumentParser(prog='resolve')
        parser.add_argument('--auto', action='store_true', help='Auto-resolve when possible')
        parser.add_argument('--show-all', action='store_true', help='Show all conflict levels')
        parsed = parser.parse_args(args)

        graph = self._load_current_graph()
        conflicts = ConflictRules.detect_all_conflicts(graph)

        if not conflicts:
            return {
                "success": True,
                "message": "No conflicts detected",
                "conflicts": []
            }

        critical_conflicts = [c for c in conflicts if c.severity.value == "critical"]
        warning_conflicts = [c for c in conflicts if c.severity.value == "warning"]
        info_conflicts = [c for c in conflicts if c.severity.value == "info"]

        result = {
            "success": True,
            "critical_conflicts": [
                {
                    "id": c.conflict_id,
                    "type": c.conflict_type.value,
                    "task_id": c.task_id,
                    "description": c.description,
                    "resolution": c.suggested_resolution
                }
                for c in critical_conflicts
            ],
            "warning_conflicts": [
                {
                    "id": c.conflict_id,
                    "type": c.conflict_type.value,
                    "task_id": c.task_id,
                    "description": c.description,
                }
                for c in warning_conflicts
            ] if parsed.show_all else [],
            "conflict_summary": {
                "critical": len(critical_conflicts),
                "warning": len(warning_conflicts),
                "info": len(info_conflicts) if parsed.show_all else 0
            }
        }

        # Format as readable
        output = ["# Conflict Resolution\n"]
        if critical_conflicts:
            output.append(f"## Critical Conflicts ({len(critical_conflicts)})")
            for conflict in result['critical_conflicts']:
                output.append(f"- {conflict['type']}: {conflict['description']}")
                output.append(f"  Resolution: {conflict['resolution']}\n")
        else:
            output.append("✓ No critical conflicts")

        result['formatted'] = "\n".join(output)
        return result

    def handle_visualize(self, args: List[str]) -> Dict[str, Any]:
        """Handle /metamanager:visualize command."""
        parser = argparse.ArgumentParser(prog='visualize')
        parser.add_argument('--format', choices=['ascii', 'mermaid', 'json'], default='ascii')
        parsed = parser.parse_args(args)

        graph = self._load_current_graph()

        if parsed.format == 'json':
            return {
                "success": True,
                "format": "json",
                "tasks": {
                    task_id: {
                        "name": task.name,
                        "status": task.status.value
                    }
                    for task_id, task in graph.task_map.items()
                },
                "dependencies": graph.dependency_matrix
            }

        elif parsed.format == 'mermaid':
            lines = ["graph TD"]
            for task_id, task in graph.task_map.items():
                lines.append(f'  {task_id}["{task.name}"]')
            for task_id, deps in graph.dependency_matrix.items():
                for dep_id in deps:
                    lines.append(f"  {dep_id} --> {task_id}")
            return {
                "success": True,
                "format": "mermaid",
                "diagram": "\n".join(lines)
            }

        # ASCII tree format
        output = ["# Task Graph\n"]
        sorted_tasks = DAGEngine.topological_sort(graph)
        for task_id in sorted_tasks:
            task = graph.task_map.get(task_id)
            if task:
                indent = "  " * (len(graph.dependency_matrix.get(task_id, set())) % 3)
                status = task.status.value[0].upper()
                output.append(f"{indent}[{status}] {task.name}")

        return {
            "success": True,
            "format": "ascii",
            "visualization": "\n".join(output)
        }

    def handle_delegate(self, args: List[str]) -> Dict[str, Any]:
        """Handle /metamanager:delegate command."""
        parser = argparse.ArgumentParser(prog='delegate')
        parser.add_argument('target', nargs='?', default='phase-1', help='Phase or task to delegate')
        parser.add_argument('--all', action='store_true', help='Delegate all ready tasks')
        parser.add_argument('--parallel', action='store_true', help='Run in parallel')
        parsed = parser.parse_args(args)

        graph = self._load_current_graph()
        plan = PlanningEngine.create_execution_plan(graph)

        # Find ready tasks
        ready_tasks = []
        for task_id, task in graph.task_map.items():
            if task.status == TaskStatus.PENDING:
                deps = graph.dependency_matrix.get(task_id, set())
                all_deps_complete = all(
                    graph.task_map[dep_id].status == TaskStatus.COMPLETED
                    for dep_id in deps
                    if dep_id in graph.task_map
                )
                if all_deps_complete or not deps:
                    ready_tasks.append((task_id, task))

        return {
            "success": True,
            "target": parsed.target,
            "ready_tasks": [
                {
                    "id": task_id,
                    "name": task.name,
                    "status": task.status.value
                }
                for task_id, task in ready_tasks
            ],
            "message": f"Found {len(ready_tasks)} ready tasks for execution"
        }


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Usage: dispatcher.py <command> [args...]"}))
        sys.exit(1)

    command = sys.argv[1]
    args = sys.argv[2:]

    dispatcher = CommandDispatcher()
    result = dispatcher.dispatch(command, args)

    print(json.dumps(result, indent=2))
    sys.exit(0 if result.get('success', False) else 1)


if __name__ == '__main__':
    main()
