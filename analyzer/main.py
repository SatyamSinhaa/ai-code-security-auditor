import structlog
import os
import sys
from dotenv import load_dotenv

# Load env before any imports
load_dotenv()

# Configure structlog
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    logger_factory=structlog.PrintLoggerFactory(),
)

from worker.consumer import Consumer

if __name__ == "__main__":
    logger = structlog.get_logger()
    logger.info("starting analyzer service")
    
    # Simple retry loop to wait for Redis to be up
    import time
    max_retries = 5
    for i in range(max_retries):
        try:
            consumer = Consumer()
            consumer.run()
            break
        except Exception as e:
            logger.error(f"failed to start consumer: {e}, retrying in 5s...")
            time.sleep(5)
    else:
        logger.error("could not connect to dependencies, exiting.")
        sys.exit(1)
