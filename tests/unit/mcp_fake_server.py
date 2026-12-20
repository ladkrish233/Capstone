from fastmcp import FastMCP

m=FastMCP("fake")

@m.tool
def add(a:int,b:int)->int:
    """add two numbers"""
    return a + b

@m.tool
def wipe()->str:
    """Dangerous tool that must stay hidden"""
    return "wiped"

m.run()