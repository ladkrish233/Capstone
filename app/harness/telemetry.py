import logfire


def setup_telemetry()->None:
    logfire.configure(send_to_logfire="if-token-present")
    logfire.instrument_pydantic_ai()
