import sys
import pandas as pd
from sqlalchemy import text

# ---------- import local --------------
from configs import config as C
import etl.FeedBase as F

# ---------- logging --------------
import logbook
log = logbook.Logger("Feed_miso_rt_hourly_manual_fix")

jw_data = {}


class Feed_miso_rt_hourly_manual_fix(F.FeedBase):
    def __init__(self):
        super(Feed_miso_rt_hourly_manual_fix, self).__init__("miso_rt_hourly_manual_fix")

    def setup(self):
        pass

    def load(self):
        log.info("load csv from {}".format(self.input_file))

        if self.input_file is None:
            raise RuntimeError("input_file is required, please pass --input-file miso_fix.csv")

        if self.feed_date is None:
            raise RuntimeError("feed_date is required, please pass -d YYYY-MM-DD")

        ddate = self.feed_date.strftime("%Y-%m-%d")

        df = pd.read_csv(self.input_file)
        log.info("read csv done, shape {}".format(df.shape))

        rows = []

        for _, row in df.iterrows():
            name = str(row["Node"]).strip()
            metric = str(row["Value"]).strip().lower()

            if metric not in ("lmp", "mlc", "mcc"):
                continue

            for hour in range(17, 25):
                col = "HE {}".format(hour)

                if col not in df.columns:
                    continue

                value = row[col]

                if pd.isna(value):
                    continue

                rows.append({
                    "ddate": ddate,
                    "hour": hour,
                    "name": name,
                    "metric": metric,
                    "value": float(value),
                })

        log.info("parsed rows: {}".format(len(rows)))

        if len(rows) == 0:
            log.warning("no rows to insert/update")
            return

        df_fix = pd.DataFrame(rows)

        df_fix["lmp"] = None
        df_fix["mlc"] = None
        df_fix["mcc"] = None

        df_fix.loc[df_fix["metric"] == "lmp", "lmp"] = df_fix["value"]
        df_fix.loc[df_fix["metric"] == "mlc", "mlc"] = df_fix["value"]
        df_fix.loc[df_fix["metric"] == "mcc", "mcc"] = df_fix["value"]

        df_fix = df_fix[["ddate", "hour", "name", "lmp", "mlc", "mcc"]]

        df_fix = df_fix.groupby(
            ["ddate", "hour", "name"],
            as_index=False
        ).agg({
            "lmp": "first",
            "mlc": "first",
            "mcc": "first",
        })

        log.info("bulk rows after grouping: {}".format(len(df_fix)))

        engine = C.get_db_engine("mkt")

        with engine.connect() as connection:
            trans = connection.begin()

            try:
                tmp_table = "tmp_miso_price_rt_hourly_fix"

                connection.execute(text(
                    "DROP TEMPORARY TABLE IF EXISTS {}".format(tmp_table)
                ))

                connection.execute(text("""
                    CREATE TEMPORARY TABLE {} (
                        ddate date NOT NULL,
                        hour int NOT NULL,
                        name varchar(64) NOT NULL,
                        lmp float DEFAULT NULL,
                        mlc float DEFAULT NULL,
                        mcc float DEFAULT NULL,
                        PRIMARY KEY (ddate, hour, name)
                    )
                """.format(tmp_table)))

                log.info("write df_fix to temporary table {}".format(tmp_table))

                df_fix.to_sql(
                    name=tmp_table,
                    con=connection,
                    if_exists="append",
                    index=False,
                    chunksize=1000,
                )

                log.info("merge temp table into miso_price_rt_hourly")

                sql = """
                    INSERT INTO miso_price_rt_hourly
                        (ddate, hour, name, lmp, mlc, mcc)
                    SELECT
                        ddate, hour, name, lmp, mlc, mcc
                    FROM {}
                    ON DUPLICATE KEY UPDATE
                        lmp = COALESCE(VALUES(lmp), miso_price_rt_hourly.lmp),
                        mlc = COALESCE(VALUES(mlc), miso_price_rt_hourly.mlc),
                        mcc = COALESCE(VALUES(mcc), miso_price_rt_hourly.mcc)
                """.format(tmp_table)

                connection.execute(text(sql))

                trans.commit()
                log.info("commit done")

            except Exception:
                trans.rollback()
                raise

        jw_data.update({
            "data_type": "json",
            "data": {
                "ddate": ddate,
                "rows_raw": len(rows),
                "rows_grouped": len(df_fix),
            },
        })

        log.info("done bulk insert/update miso_price_rt_hourly")


def main(argv):
    log.info("argv : \n{}".format(argv))

    fb = Feed_miso_rt_hourly_manual_fix()
    fb.execute(argv)

    log.info("fb: \n{}".format(fb))
    log.info("done")

    return jw_data


if __name__ == "__main__":
    C.init_logging(name=__file__)

    argv = sys.argv[1:]
    main(argv)

    log.info("done")
