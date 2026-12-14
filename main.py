from __future__ import annotations
import logging
from dotenv import load_dotenv
from bloomcode_bot.config import Config
from bloomcode_bot.bot import BloomCodeBot

def main():
    load_dotenv()
    config = Config.load()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    bot = BloomCodeBot(config)
    bot.run(config.token, log_handler=None)

if __name__ == "__main__":
    main()
