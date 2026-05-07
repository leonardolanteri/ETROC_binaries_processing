from datetime import datetime
from pathlib import Path
import re
from pydantic import BaseModel, ValidationError
from typing import Literal, Union

class HVReading(BaseModel):
    timestamp: datetime
    channel: int
    value_type: Literal["VMon", "IMonL", "IMonH", "Pw", "ChStatus", "VSet", "ISet"]
    value: Union[float, Literal["false", "true"]]


class HVError(Exception):
    ...

class HVParser:
    def __init__(self, log_path: Path, reading_timeout_limit: int = 60):
        """
        Reads from a CAENGECO2020.log file, for a CAEN 4 Ch NIM/Desktop Programmable HV Power Supply (NDT1471)
        
        log_path: path to log file for HV supply
        reading_timeout_limit: (seconds) how long can HV log timeout before throwing error?
        """
        self.log_path = log_path
        self.reading_timeout_limit = reading_timeout_limit
        with open(self.log_path) as f:
            self.raw_lines = f.readlines()

        # EXAMPLE: [2024-10-27T15:34:37]: [terter] bd [0] ch [1] par [VMon] val [2650.1];
        self.pattern = re.compile(r"\[(?P<timestamp>\S+)\]: \[\S+\] bd \[\d+] ch \[(?P<channel>\d+)\] par \[(?P<value_type>\w+)\] val \[(?P<value>\S+)\]")

    def get_last_reading(self, channel: int, value_type: str) -> Union[HVReading, None]:
        for line in reversed(self.raw_lines):
            match = re.match(self.pattern, line)
            if not match:
                continue
            try:
                hv_reading = HVReading(
                    timestamp  = match.group('timestamp'),
                    channel    = match.group("channel"),
                    value_type = match.group("value_type"),
                    value      = match.group("value")
                )
            except ValidationError:
                # Something weird probably happened in the log
                # Examples:
                # [2024-10-27[2024-10-27T19:00:08]: [terter] bd [0] ch [3] par [IMonH] val [23.03];
                # [2024-10-27T17:06:32]: [terter] bd [0] ch [3] par [IMonH] val [2024-10-27T17:08:11]: [terter] bd [0] ch [3] par [IMonH] val [26.395];
                continue
            
            if hv_reading.channel == channel and hv_reading.value_type == value_type:
                return hv_reading
    
    def get_last_IMon_reading(self, channel: int) -> float:
        """Return the most recent IMon reading (either IMonL or IMonH) for the given channel."""
        imon_l = self.get_last_reading(channel, "IMonL")
        imon_h = self.get_last_reading(channel, "IMonH")

        if imon_l is None and imon_h is None:
            raise HVError(f"For channel {channel} there is no IMonL or IMonH reading.")

        if imon_l is None:
            latest = imon_h
        elif imon_h is None:
            latest = imon_l
        else:
            # pick the one closes to now
            now = datetime.now()
            time_diff_l = abs((now - imon_l.timestamp).total_seconds())
            time_diff_h = abs((now - imon_h.timestamp).total_seconds())

            if time_diff_l <= time_diff_h:
                latest = imon_l
            else:
                latest = imon_h

        if self.is_old_reading(latest):
            minutes = self.reading_timeout_limit / 60
            raise HVError(f"HV has not read out Channel {channel} in {minutes} minutes")

        return latest.value

    
    def get_last_VMon_reading(self, channel: int) -> float:
        last_VMon = self.get_last_reading(channel, "VMon")

        if last_VMon is None:
            raise HVError(f"For channel {channel}, there is no VMon reading. ")

        if self.is_old_reading(last_VMon):
            raise HVError(f"HV has not read out Channel {channel} in {self.reading_timeout_limit/60} minutes")

        return last_VMon.value
    
    def is_old_reading(self, reading: HVReading) -> bool:
        time_diff = (datetime.now() - reading.timestamp).seconds
        return time_diff >= self.reading_timeout_limit
    



if __name__ == "__main__":
    log_path = Path("/home/etl/CAENGECO2020.log")
    hv_parser = HVParser(log_path)

    print(hv_parser.get_last_IMon_reading(2))
    print(hv_parser.get_last_IMon_reading(2))
