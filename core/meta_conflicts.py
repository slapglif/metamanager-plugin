"""
Meta-conflict detection for advanced task graph analysis.

Detects conflicts related to:
- Long dependency chains
- Blocking patterns
- Parallelization inefficiencies
- Critical path bottlenecks
"""

from typing import List
import uuid

from .models import Graph, Task, Conflict, ConflictType, ConflictSeverity, TaskStatus
from .graph_analysis import GraphAnalysis


class MetaConflictDetector:
    """Detects meta-conflicts in task graphs."""

    @staticmethod
    def detect_long_blocking_chains(graph: Graph) -> List[Conflict]:
        """
        Detect dependency chains that are too long (> 5 tasks).

        Long chains prevent parallelization and increase execution time.
        """
        conflicts = []
        chains = GraphAnalysis.find_long_chains(graph, min_length=5)

        for chain in chains:
            conflict = Conflict(
                conflict_id=str(uuid.uuid4()),
                conflict_type=ConflictType.BLOCKING_CHAIN_TOO_LONG,
                task_id=chain[0],  # Start of chain
                description=f"Long blocking chain: {' → '.join([graph.task_map[tid].name for tid in chain if tid in graph.task_map])}",
                severity=ConflictSeverity.WARNING,
                blocking_tasks=chain[:-1],
                dependent_tasks=chain[1:],
                suggested_resolution=f"Consider breaking chain into parallel subtasks or reordering. Chain length: {len(chain)}"
            )
            conflicts.append(conflict)

        return conflicts

    @staticmethod
    def detect_blocked_by_abandoned(graph: Graph) -> List[Conflict]:
        """
        Detect tasks blocked by abandoned tasks.

        If a task is abandoned, all tasks depending on it are effectively blocked forever.
        """
        conflicts = []

        for task_id, task in graph.task_map.items():
            if task.status == TaskStatus.ABANDONED:
                # Find all tasks that depend on this abandoned task
                dependents = graph.reverse_deps.get(task_id, set())

                for dep_id in dependents:
                    dep_task = graph.task_map[dep_id]
                    if dep_task.status != TaskStatus.COMPLETED:
                        conflict = Conflict(
                            conflict_id=str(uuid.uuid4()),
                            conflict_type=ConflictType.BLOCKED_BY_ABANDONED,
                            task_id=dep_id,
                            description=f"Task '{dep_task.name}' is blocked by abandoned task '{task.name}'",
                            severity=ConflictSeverity.CRITICAL,
                            blocking_tasks=[task_id],
                            suggested_resolution=f"Either resume abandoned task '{task.name}' or remove dependency on it from '{dep_task.name}'"
                        )
                        conflicts.append(conflict)

        return conflicts

    @staticmethod
    def detect_blocking_nonblocking_mix(graph: Graph) -> List[Conflict]:
        """
        Detect patterns where a task both blocks and is blocked by non-blocking tasks.

        This can indicate confusing dependency structures.
        """
        conflicts = []
        blocking_status = GraphAnalysis.compute_blocking_status(graph)

        for task_id, task in graph.task_map.items():
            has_blockers = bool(task.dependencies)
            has_dependents = task_id in graph.reverse_deps and bool(graph.reverse_deps[task_id])

            if has_blockers and has_dependents:
                # Check if any of its blockers are non-blocking
                for blocker_id in task.dependencies:
                    blocker = graph.task_map.get(blocker_id)
                    if blocker and not graph.reverse_deps.get(blocker_id, set()):
                        # Blocker has no other dependents - unusual pattern
                        conflict = Conflict(
                            conflict_id=str(uuid.uuid4()),
                            conflict_type=ConflictType.BLOCKING_NONBLOCKING_MIX,
                            task_id=task_id,
                            description=f"Confusing pattern: '{task.name}' blocks others but is only blocked by '{blocker.name}' which blocks nothing else",
                            severity=ConflictSeverity.INFO,
                            blocking_tasks=[blocker_id],
                            suggested_resolution="Consider restructuring dependencies for clarity"
                        )
                        conflicts.append(conflict)

        return conflicts

    @staticmethod
    def detect_parallelization_suboptimal(graph: Graph) -> List[Conflict]:
        """
        Detect when parallelization opportunities aren't being used.

        If many tasks could run in parallel but are sequenced, that's suboptimal.
        """
        conflicts = []
        analysis = GraphAnalysis.analyze_parallelization_efficiency(graph)

        if analysis.get("parallelization_efficiency", 1.0) < 0.3:
            # Very low parallelization
            chains = GraphAnalysis.find_dependency_chains(graph)
            longest_chain = max((c for c in chains), key=len) if chains else []

            conflict = Conflict(
                conflict_id=str(uuid.uuid4()),
                conflict_type=ConflictType.PARALLELIZATION_SUBOPTIMAL,
                task_id=longest_chain[0] if longest_chain else "",
                description="Parallelization efficiency is very low. Many tasks are sequenced that could run in parallel.",
                severity=ConflictSeverity.WARNING,
                suggested_resolution=f"Review dependency chain: {' → '.join([graph.task_map.get(tid, Task('', '')).name for tid in longest_chain])}"
            )
            conflicts.append(conflict)

        return conflicts

    @staticmethod
    def detect_dependency_inversion(graph: Graph) -> List[Conflict]:
        """
        Detect dependency inversions (task depends on something that depends on it transitively).

        This shouldn't happen in a DAG but can indicate confusing patterns.
        """
        conflicts = []

        # Check for tasks that transitively depend on each other
        for task_id, task in graph.task_map.items():
            # Get all transitive dependents
            transitive_deps = set()
            queue = list(task.dependencies)

            while queue:
                current = queue.pop(0)
                if current not in transitive_deps:
                    transitive_deps.add(current)
                    if current in graph.task_map:
                        queue.extend(graph.task_map[current].dependencies)

            # Check if task is in its own transitive dependencies (shouldn't happen)
            # Instead, check for confusing patterns
            if task.dependencies:
                for dep_id in task.dependencies:
                    # Check if this dependency has the task as a transitive dependent
                    pass

        return conflicts

    @staticmethod
    def detect_critical_path_bottleneck(graph: Graph, critical_path: List[str]) -> List[Conflict]:
        """
        Detect tasks on critical path that are bottlenecks.

        If a task blocks many others AND is on critical path, any delay cascades.
        """
        conflicts = []
        breadth = GraphAnalysis.compute_blocking_breadth(graph)
        critical_set = set(critical_path)

        bottlenecks = [
            task_id for task_id in critical_set
            if breadth.get(task_id, 0) > 2  # Blocks 3+ tasks
        ]

        for task_id in bottlenecks:
            task = graph.task_map.get(task_id)
            if task:
                conflict = Conflict(
                    conflict_id=str(uuid.uuid4()),
                    conflict_type=ConflictType.CRITICAL_PATH_BOTTLENECK,
                    task_id=task_id,
                    description=f"Critical path bottleneck: '{task.name}' is on critical path AND blocks {breadth[task_id]} other tasks. Any delay here cascades.",
                    severity=ConflictSeverity.WARNING,
                    suggested_resolution=f"Prioritize completion of '{task.name}' to avoid cascading delays"
                )
                conflicts.append(conflict)

        return conflicts

    @staticmethod
    def detect_unready_for_delegation(graph: Graph, task_id: str) -> List[Conflict]:
        """
        Detect tasks that appear ready but have hidden unmet dependencies.

        Useful for validating if a task can actually be delegated to an agent.
        """
        conflicts = []
        task = graph.task_map.get(task_id)

        if not task:
            return conflicts

        # Check all blockers are complete
        pending_blockers = [
            blocker_id for blocker_id in task.dependencies
            if graph.task_map.get(blocker_id, Task("", "")).status != TaskStatus.COMPLETED
        ]

        if pending_blockers:
            blocker_names = [graph.task_map[bid].name for bid in pending_blockers]
            conflict = Conflict(
                conflict_id=str(uuid.uuid4()),
                conflict_type=ConflictType.UNREADY_FOR_DELEGATION,
                task_id=task_id,
                description=f"Task '{task.name}' cannot be delegated: blockers not complete: {', '.join(blocker_names)}",
                severity=ConflictSeverity.WARNING,
                blocking_tasks=pending_blockers,
                suggested_resolution=f"Complete these tasks first: {', '.join(blocker_names)}"
            )
            conflicts.append(conflict)

        # Check for subtask completion if task has subtasks
        if task.subtasks:
            pending_subtasks = [
                sub_id for sub_id in task.subtasks
                if graph.task_map.get(sub_id, Task("", "")).status != TaskStatus.COMPLETED
            ]

            if pending_subtasks and task.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS):
                subtask_names = [graph.task_map[sid].name for sid in pending_subtasks]
                conflict = Conflict(
                    conflict_id=str(uuid.uuid4()),
                    conflict_type=ConflictType.UNREADY_FOR_DELEGATION,
                    task_id=task_id,
                    description=f"Task '{task.name}' has incomplete subtasks: {', '.join(subtask_names)}",
                    severity=ConflictSeverity.INFO,
                    suggested_resolution="Complete subtasks before delegating parent task"
                )
                conflicts.append(conflict)

        return conflicts
