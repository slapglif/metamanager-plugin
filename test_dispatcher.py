#!/usr/bin/env python3
"""
Integration test for the metamanager dispatcher.
"""

import sys
sys.path.insert(0, '/home/mikeb/.claude/plugins/marketplaces/local/plugins/metamanager-plugin')

from core.models import Graph, Task, TaskStatus
from core.dag_engine import DAGEngine
from dispatcher import CommandDispatcher


def create_sample_graph():
    """Create a sample task graph for testing."""
    graph = Graph(graph_id="test-project")

    # Create sample tasks
    tasks = [
        Task(id="1", name="Design System", status=TaskStatus.COMPLETED, dependencies=set()),
        Task(id="2", name="Implement Backend", status=TaskStatus.COMPLETED, dependencies={"1"}),
        Task(id="3", name="Create API Endpoints", status=TaskStatus.IN_PROGRESS, dependencies={"2"}),
        Task(id="4", name="Build Frontend", status=TaskStatus.PENDING, dependencies={"1"}),
        Task(id="5", name="Integration Testing", status=TaskStatus.PENDING, dependencies={"3", "4"}),
        Task(id="6", name="Deploy to Production", status=TaskStatus.PENDING, dependencies={"5"}),
    ]

    # Add to graph and build dependency matrix as sets
    for task in tasks:
        graph.task_map[task.id] = task
        graph.dependency_matrix[task.id] = set(task.dependencies) if task.dependencies else set()

        # Build reverse dependencies
        for dep_id in task.dependencies:
            if dep_id not in graph.reverse_deps:
                graph.reverse_deps[dep_id] = set()
            graph.reverse_deps[dep_id].add(task.id)

    return graph


def test_analyze():
    """Test analyze command."""
    print("\n=== Testing ANALYZE command ===")
    dispatcher = CommandDispatcher()

    # Mock the load function to return our sample graph
    import dispatcher as disp_module
    original_load = disp_module.SupermemoryClient.load_graph
    disp_module.SupermemoryClient.load_graph = lambda x: create_sample_graph()

    result = dispatcher.handle_analyze([])

    disp_module.SupermemoryClient.load_graph = original_load

    print("Result:", result)
    assert result["success"], "Analyze should succeed"
    assert result["summary"]["total_tasks"] == 6, "Should have 6 tasks"
    print("✓ ANALYZE test passed")


def test_plan():
    """Test plan command."""
    print("\n=== Testing PLAN command ===")
    dispatcher = CommandDispatcher()

    import dispatcher as disp_module
    original_load = disp_module.SupermemoryClient.load_graph
    disp_module.SupermemoryClient.load_graph = lambda x: create_sample_graph()

    result = dispatcher.handle_plan([])

    disp_module.SupermemoryClient.load_graph = original_load

    print("Result:", result)
    assert result["success"], "Plan should succeed"
    assert "phases" in result["plan"], "Should have phases"
    print("✓ PLAN test passed")


def test_resolve():
    """Test resolve command."""
    print("\n=== Testing RESOLVE command ===")
    dispatcher = CommandDispatcher()

    import dispatcher as disp_module
    original_load = disp_module.SupermemoryClient.load_graph
    disp_module.SupermemoryClient.load_graph = lambda x: create_sample_graph()

    result = dispatcher.handle_resolve([])

    disp_module.SupermemoryClient.load_graph = original_load

    print("Result:", result)
    assert result["success"], "Resolve should succeed"
    print("✓ RESOLVE test passed")


def test_visualize():
    """Test visualize command."""
    print("\n=== Testing VISUALIZE command ===")
    dispatcher = CommandDispatcher()

    import dispatcher as disp_module
    original_load = disp_module.SupermemoryClient.load_graph
    disp_module.SupermemoryClient.load_graph = lambda x: create_sample_graph()

    result = dispatcher.handle_visualize(["--format", "ascii"])

    disp_module.SupermemoryClient.load_graph = original_load

    print("Result:", result)
    assert result["success"], "Visualize should succeed"
    assert "visualization" in result, "Should have visualization"
    print("✓ VISUALIZE test passed")


def test_delegate():
    """Test delegate command."""
    print("\n=== Testing DELEGATE command ===")
    dispatcher = CommandDispatcher()

    import dispatcher as disp_module
    original_load = disp_module.SupermemoryClient.load_graph
    disp_module.SupermemoryClient.load_graph = lambda x: create_sample_graph()

    result = dispatcher.handle_delegate([])

    disp_module.SupermemoryClient.load_graph = original_load

    print("Result:", result)
    assert result["success"], "Delegate should succeed"
    print("✓ DELEGATE test passed")


if __name__ == '__main__':
    try:
        test_analyze()
        test_plan()
        test_resolve()
        test_visualize()
        test_delegate()
        print("\n✅ All tests passed!")
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
