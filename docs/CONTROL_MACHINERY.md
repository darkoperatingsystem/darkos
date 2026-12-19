# DarkOS Control Machinery & Automation Structures

To drive automation, run execution loops, and throttle production in the Dark Software Factory, DarkOS utilizes a formalized **Control Machinery Layer**.

## Control Structures

The execution engine is the hand-rolled state machine built by `src/darkos/control/machinery.py`, running on the pure-Python `StateGraph` in `src/darkos/control/graph.py`. LangGraph is not a dependency of this project; if it happens to be installed, its `StateGraph` is used instead.

### Considered, not adopted

- **Temporal** (durable execution across restarts): not a dependency and not wired. State persistence is limited to the optional checkpointer in `src/darkos/control/checkpointer.py`.

## The Factory Roles (Agents)

The factory floor is driven by specialized nodes, codified in `src/darkos/control/roles.py`:

1. **Factory Manager (`factory_manager_node`)**
   - Coordinates overall milestone execution.
   - Throttles production (enforces anti-spinning rules if convergence fails).
   - Handles final shipping and tagging.
2. **Supervisor (`supervisor_node`)**
   - Manages a specific phase or ticket. 
   - Ensures the output aligns with the spec (`PLAN.md`).
3. **Line Lead (`line_lead_node`)**
   - The primary executor. Runs the tight TDD (Test-Driven Development) loop.
   - Modifies files, synthesizes tools, and writes logic.
4. **Safety Officer (`safety_officer_node`)**
   - The dual-gate introspection node. 
   - Halts the conveyor belt if cognitive complexity budgets are breached or if insecure patterns (e.g., shell injection) are detected.

## The Loop Machinery

Codified in `src/darkos/control/machinery.py`, the state machine operates as follows:

```mermaid
flowchart TD
    Manager[Factory Manager] --> Supervisor
    Supervisor -->|Delegates Task| LineLead[Line Lead]
    LineLead -->|Submits Work| Safety[Safety Officer]
    
    Safety -->|Violations Found| LineLead
    Safety -->|Critical Failure| Manager
    Safety -->|Passed| Supervisor
    
    Supervisor -->|Phase Incomplete| LineLead
    Supervisor -->|Phase Complete| Manager
    Manager -->|Ship| END
```
