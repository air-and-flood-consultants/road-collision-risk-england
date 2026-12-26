"""An MCP server, so an AI assistant can ask the same questions: road-collision-risk-mcp"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__, tool

server = MCPServer(
    "road-collision-risk-england",
    version=__version__,
    instructions="Injury collisions that the police recorded on a stretch of road in England from 2021 to 2025, beside the number expected on roads like it and a blend of the two. Always give the record, the expected number, the blend with its range, and the verdict together. "
    "Most stretches are 'too thin to judge': say so plainly and do not turn it into good or bad news. Never call a road safe or dangerous, never give a cause, and never advise on speed limits or crossings. More than expected may only mean a busy road. Pass on every line of 'read_this'. If 'same_name_other_number' is not empty, say beside the figures what they leave out. "
    "The range is for the long-run number and not for the next count: never say that it held 80% of later counts. That was a wider range, which is not in the answer. "
    "Damage-only crashes, near misses and injuries nobody reported are not in the record. Ask the user for the road and the place when they are missing.",
)


def _ask(question, *args) -> dict:
    """Pass the reason on, so the assistant can put it right instead of guessing."""
    try:
        return question(*args)
    except tool.CannotAnswer as e:
        raise ToolError(str(e)) from e


@server.tool()
def road_record(name: str, where: str, km: float = 2.0) -> dict:
    """A named or numbered road in England near a place, as a whole and stretch by stretch: recorded, expected, blend with range, verdict. ``name`` is such as "Lower Road" or "A2". ``where`` is a full postcode or "latitude, longitude". ``km`` is how much of the road to take. Slip roads and roundabouts are left out unless there is nothing else: ``only_slip_roads_or_roundabouts`` says so. One part of a street can have a road number and the next another one, or none. Asked by name, only the part nearest to the place is added up: ``same_name_other_number`` lists the others with their record, and ``ask`` in it is the question that shows them. ``ask`` is null where no point was found that opens that part and not another one of the same name: then say so, and do not make up a question."""
    return _ask(tool.road, name, where, km)


@server.tool()
def nearest_stretch(where: str) -> dict:
    """The stretch of road nearest to a full postcode or "latitude, longitude" in England, with the same figures."""
    return _ask(tool.stretch, where)


@server.tool()
def council_list(council: str, most: int = 10, kind: str = "all") -> dict:
    """Stretches in one council that looks after roads (county, unitary, borough) whose record is clearly more than expected on roads like them. ``kind`` is "all", "main" or "minor"."""
    return _ask(tool.council, council, most, kind)


def main():
    server.run()


if __name__ == "__main__":
    main()
