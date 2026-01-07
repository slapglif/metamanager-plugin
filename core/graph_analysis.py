"""
Advanced graph analysis for task dependencies.

Provides analysis of:
- Blocking vs non-blocking relationships
- Dependency chain detection
- Parallelization opportunities
- Meta-conflicts and bottlenecks
"""

from typing import Dict, List, Set, Tuple
from collections import defaultdict

from .models import Graph, Task, TaskBlockingStatus


class GraphAnalysis:
    """Advanced analysis of task graphs."""

    @staticmethod
    def compute_blocking_status(graph: Graph) -> Dict[str, TaskBlockingStatus]:
        """
        Compute blocking status for each task.

        Returns:
            Dict mapping task_id to TaskBlockingStatus
        """
        blocking_status = {}

        for task_id, task in graph.task_map.items():
            has_deps = bool(task.dependencies)
            has_dependents = task_id in graph.reverse_deps and bool(graph.reverse_deps[task_id])

            if has_deps and has_dependents:
                blocking_status[task_id] = TaskBlockingStatus.BLOCKING
            elif has_deps and not has_dependents:
                blocking_status[task_id] = TaskBlockingStatus.NON_BLOCKING
            elif not has_deps and has_dependents:
                blocking_status[task_id] = TaskBlockingStatus.BLOCKED
            else:
                blocking_status[task_id] = TaskBlockingStatus.INDEPENDENT

        return blocking_status

    @staticmethod
    def compute_chain_depths(graph: Graph) -> Dict[str, int]:
        """
        Compute dependency chain depth for each task.

        Depth 0: No dependencies (root tasks)
        Depth 1: Depends on root tasks
        Depth N: Longest path from any root

        Returns:
            Dict mapping task_id to chain depth
        """
        depths = {}

        # Start with root tasks (depth 0)
        roots = [tid for tid in graph.task_map.keys() if not graph.task_map[tid].dependencies]
        for root_id in roots:
            depths[root_id] = 0

        # Use BFS to assign depths
        visited = set(roots)
        queue = roots[:]

        while queue:
            current_id = queue.pop(0)
            current_depth = depths[current_id]

            # Get dependents of this task
            dependents = graph.reverse_deps.get(current_id, set())
            for dep_id in dependents:
                new_depth = current_depth + 1
                if dep_id not in depths:
                    depths[dep_id] = new_depth
                else:
                    # Use maximum depth if task has multiple blockers
                    depths[dep_id] = max(depths[dep_id], new_depth)

                if dep_id not in visited:
                    visited.add(dep_id)
                    queue.append(dep_id)

        # Ensure all tasks have a depth
        for task_id in graph.task_map.keys():
            if task_id not in depths:
                depths[task_id] = 0

        return depths

    @staticmethod
    def compute_blocking_breadth(graph: Graph) -> Dict[str, int]:
        """
        Compute how many tasks each task blocks.

        Returns:
            Dict mapping task_id to number of tasks it blocks
        """
        breadth = defaultdict(int)

        for task_id, task in graph.task_map.items():
            for dep_id in task.dependencies:
                breadth[dep_id] += 1

        # Ensure all tasks have an entry
        for task_id in graph.task_map.keys():
            if task_id not in breadth:
                breadth[task_id] = 0

        return dict(breadth)

    @staticmethod
    def find_dependency_chains(graph: Graph) -> List[List[str]]:
        """
        Find all dependency chains (longest paths).

        A chain is a sequence of tasks where each depends on the previous.

        Returns:
            List of chains, each chain is a list of task IDs in order
        """
        chains = []

        # For each root task, find all chains starting from it
        roots = [tid for tid in graph.task_map.keys() if not graph.task_map[tid].dependencies]

        def dfs_chain(task_id: str, current_chain: List[str]) -> None:
            """DFS to find all chains from a task."""
            current_chain.append(task_id)

            # Get dependents
            dependents = graph.reverse_deps.get(task_id, set())

            if not dependents:
                # Leaf node - add this chain
                chains.append(current_chain[:])
            else:
                # Continue chains through each dependent
                for dep_id in dependents:
                    dfs_chain(dep_id, current_chain)

            current_chain.pop()

        for root_id in roots:
            dfs_chain(root_id, [])

        # If no roots found, return empty
        if not chains and graph.task_map:
            # Graph may have cycles or disconnected components
            chains = [[task_id] for task_id in graph.task_map.keys()]

        return chains

    @staticmethod
    def find_long_chains(graph: Graph, min_length: int = 4) -> List[List[str]]:
        """
        Find dependency chains that are too long (potential bottlenecks).

        Args:
            graph: Task graph
            min_length: Minimum chain length to consider "long"

        Returns:
            List of long chains
        """
        all_chains = GraphAnalysis.find_dependency_chains(graph)
        return [chain for chain in all_chains if len(chain) >= min_length]

    @staticmethod
    def find_parallelizable_groups(graph: Graph) -> List[Set[str]]:
        """
        Find groups of tasks that can run in parallel.

        Tasks can run in parallel if they have no dependencies on each other
        and all share the same set of blockers.

        Returns:
            List of sets, each set contains task IDs that can run together
        """
        groups = []
        processed = set()

        # Group tasks by their dependencies
        dep_groups: Dict[frozenset, List[str]] = defaultdict(list)

        for task_id, task in graph.task_map.items():
            if task_id not in processed:
                deps = frozenset(task.dependencies)
                dep_groups[deps].append(task_id)

        # Create groups from tasks with same dependencies
        for deps, task_ids in dep_groups.items():
            if len(task_ids) > 1:
                # Verify these tasks don't depend on each other
                group = []
                for task_id in task_ids:
                    can_add = True
                    for other_id in group:
                        # Check if task_id blocks other_id or vice versa
                        if (other_id in graph.reverse_deps.get(task_id, set()) or
                            task_id in graph.reverse_deps.get(other_id, set())):
                            can_add = False
                            break
                    if can_add:
                        group.append(task_id)

                if group:
                    groups.append(set(group))
                    processed.update(group)

        return groups

    @staticmethod
    def find_critical_path_tasks(graph: Graph, critical_path: List[str]) -> Set[str]:
        """
        Identify all tasks on the critical path.

        Args:
            graph: Task graph
            critical_path: List of critical path task IDs

        Returns:
            Set of task IDs on critical path
        """
        return set(critical_path)

    @staticmethod
    def find_bottleneck_tasks(graph: Graph, threshold: int = 3) -> List[Tuple[str, int]]:
        """
        Find bottleneck tasks that block many others.

        Args:
            graph: Task graph
            threshold: Number of blocked tasks to be considered a bottleneck

        Returns:
            List of (task_id, count) tuples, sorted by count descending
        """
        breadth = GraphAnalysis.compute_blocking_breadth(graph)
        bottlenecks = [
            (task_id, count)
            for task_id, count in breadth.items()
            if count >= threshold
        ]
        bottlenecks.sort(key=lambda x: x[1], reverse=True)
        return bottlenecks

    @staticmethod
    def analyze_parallelization_efficiency(graph: Graph) -> Dict[str, any]:
        """
        Analyze how well parallelization opportunities are being used.

        Returns:
            Dict with:
            - total_tasks: total number of tasks
            - max_possible_parallelization: if all parallel tasks ran together
            - current_phases: actual number of phases needed
            - efficiency: current_phases / max_possible_parallelization
        """
        if not graph.task_map:
            return {
                "total_tasks": 0,
                "max_possible_parallelization": 0,
                "current_phases": 0,
                "efficiency": 1.0,
                "recommendation": "No tasks to analyze"
            }

        total_tasks = len(graph.task_map)
        parallelizable = GraphAnalysis.find_parallelizable_groups(graph)
        max_parallel = max(len(group) for group in parallelizable) if parallelizable else 1

        # Rough estimate of current phases (could be refined)
        chains = GraphAnalysis.find_dependency_chains(graph)
        current_phases = max(len(chain) for chain in chains) if chains else 1

        efficiency = max_parallel / current_phases if current_phases > 0 else 1.0

        return {
            "total_tasks": total_tasks,
            "parallelizable_groups": len(parallelizable),
            "max_tasks_in_parallel": max_parallel,
            "longest_chain_depth": current_phases,
            "parallelization_efficiency": efficiency,
            "recommendation": "Good parallelization" if efficiency > 0.5 else "Improve parallelization by reducing chain dependencies"
        }

    @staticmethod
    def find_unblocked_ready_tasks(graph: Graph) -> List[str]:
        """
        Find tasks that are ready to execute (all blockers complete, task not complete).

        Returns:
            List of task IDs ready for execution
        """
        from .models import TaskStatus

        ready = []

        for task_id, task in graph.task_map.items():
            # Skip if already completed
            if task.status == TaskStatus.COMPLETED:
                continue

            # Check if all dependencies are complete
            deps = graph.dependency_matrix.get(task_id, set())
            all_deps_complete = all(
                graph.task_map[dep_id].status == TaskStatus.COMPLETED
                for dep_id in deps
                if dep_id in graph.task_map
            )

            if all_deps_complete:
                ready.append(task_id)

        return ready
