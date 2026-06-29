@ -1,224 +0,0 @@
from datetime import datetime, timedelta
import sys
import json
import logbook
import pandas as pd
import requests

from configs import config as C
from etl.mkt_data_process.aeso import Feed_AESO as FA

log = logbook.Logger("Feed_aeso_pool_price")

jw_data = {}


class Feed_aeso_pool_price(FA.Feed_AESO):
    def __init__(self):
        name = "Feed_aeso_pool_price"
        base_url = C.get_config("aeso_pool_price")
        api_key = C.get_config("aeso_api_key")

        super().__init__(name, base_url, api_key)
        self.table_name = "aeso_pool_price"

    def setup(self):
        log.info("Setting up AESO Pool Price API feed")

        if self.start_date:
            start_dt = pd.Timestamp(self.start_date)
        else:
            start_dt = pd.Timestamp(datetime.today() - timedelta(days=1))

        self.start_date = start_dt.strftime("%Y-%m-%d")

        self.download_url = "{}?startDate={}".format(
            self.base_url,
            self.start_date
        )

        # endDate optional
        if self.end_date:
            end_dt = pd.Timestamp(self.end_date)
            self.end_date = end_dt.strftime("%Y-%m-%d")
            self.download_url += "&endDate={}".format(self.end_date)

        if not self.stem:
            self.stem = self.name

        log.info("Download URL set to: {}".format(self.download_url))

    def download(self):
        if self.input_file:
            log.info("Skip download, input file set: {}".format(self.input_file))
            return

        headers = {
            "Cache-Control": "no-cache",
            "API-KEY": self.api_key,
        }

        log.info("Downloading AESO Pool Price API: {}".format(self.download_url))

        response = requests.get(self.download_url, headers=headers)

        if response.status_code != 200:
            raise RuntimeError(
                "HTTP error {}: {}".format(response.status_code, response.text)
            )

        if self.end_date:
            stem = "{}_{}_{}".format(
                self.stem,
                self.start_date,
                self.end_date
            )
        else:
            stem = "{}_{}".format(
                self.stem,
                self.start_date
            )

        self.input_file = self.save_feed_file(stem, response.text)

        log.info("Download successful and saved to file: {}".format(self.input_file))

    def load(self):
        log.info("Loading AESO Pool Price API file: {}".format(self.input_file))

        with open(self.input_file, "r", encoding="utf-8") as fp:
            raw = json.load(fp)

        if raw.get("responseCode") != "200":
            raise RuntimeError(
                "AESO API failed. responseCode={}, return={}".format(
                    raw.get("responseCode"),
                    raw.get("return")
                )
            )

        records = (
            raw.get("return", {})
               .get("Pool Price Report", [])
        )

        if isinstance(records, dict):
            records = [records]

        if not isinstance(records, list):
            records = []

        df = pd.DataFrame(records)

        expected_cols = [
            "begin_datetime_utc",
            "begin_datetime_mpt",
            "pool_price",
            "forecast_pool_price",
            "rolling_30day_avg",
        ]

        for col in expected_cols:
            if col not in df.columns:
                df[col] = None

        df = df[expected_cols]

        if df.empty:
            log.warning("No pool price records found")

            jw_data.update({
                "data_type": "json",
                "data": df.to_json(orient="records"),
            })

            return df

        df = df.rename(columns={
            "rolling_30day_avg": "rolling_avg"
        })

        df["begin_datetime_utc"] = pd.to_datetime(df["begin_datetime_utc"])
        df["begin_datetime_mpt"] = pd.to_datetime(df["begin_datetime_mpt"])
        df["ddate_utc"] = df["begin_datetime_utc"].dt.date
        df["hour_utc"] = df["begin_datetime_utc"].dt.hour + 1
        df["ddate_mpt"] = df["begin_datetime_mpt"].dt.date
        df["hour_mpt"] = df["begin_datetime_mpt"].dt.hour + 1

        df["pool_price"] = pd.to_numeric(df["pool_price"], errors="coerce")
        df["forecast_pool_price"] = pd.to_numeric(
            df["forecast_pool_price"],
            errors="coerce"
        )
        df["rolling_avg"] = pd.to_numeric(df["rolling_avg"], errors="coerce")
        df["lastupdate"] = datetime.now()

        df = df[[
            "begin_datetime_utc",
            "begin_datetime_mpt",
            "ddate_utc",
            "hour_utc",
            "ddate_mpt",
            "hour_mpt",
            "pool_price",
            "forecast_pool_price",
            "rolling_avg",
            "lastupdate",
        ]]

        df = df.where(pd.notnull(df), None)

        df = df.dropna(subset=[
            "begin_datetime_utc",
        ])

        log.info("Parsed {} pool price rows.".format(len(df)))
        print(df.head())

        if not self.archived_file_basename:
            if self.end_date:
                self.archived_file_basename = "{}_{}_{}.json".format(
                    self.stem,
                    self.start_date,
                    self.end_date
                )
            else:
                self.archived_file_basename = "{}_{}.json".format(
                    self.stem,
                    self.start_date
                )

        if self.feed_date is None:
            self.feed_date = datetime.today()

        log.info("Archiving files")
        if self.archive_file() is None:
            log.error("two feed files identical, failed in this run.")
            raise RuntimeError("two feed files identical, failed in this run.")

        log.info("Loading data into table: {}".format(self.table_name))
        self.load_to_database(df, self.table_name)

        jw_data.update({
            "data_type": "json",
            "data": df.to_json(orient="records"),
        })

        log.info("Data successfully loaded.")
        return df


def main(argv):
    log.info("argv : \n{}".format(argv))

    fb = Feed_aeso_pool_price()
    fb.parse_command_line(argv)
    fb.execute([])

    log.info("done")
    return jw_data


if __name__ == "__main__":
    C.init_logging(name=__file__)
    main(sys.argv[1:])
