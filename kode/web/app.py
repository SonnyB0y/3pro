"""Flask: website med søjlediagrammer (spritniveau og gnidninger pr. dag) + JSON-API med bearer token.
Kør: API_KEY=hemmelig python3 app.py   (tokenet sendes som  Authorization: Bearer hemmelig)
      (se README for miljøvariabler til databasen)"""
import hmac
import json
import os
import sys

import plotly.graph_objects as go
from flask import Flask, abort, jsonify, render_template, request
from plotly.utils import PlotlyJSONEncoder

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import db  # noqa: E402

app = Flask(__name__)
API_KEY = os.getenv("API_KEY", "")
BG = "#272b34"


def soejle_farve(r):
    """Din egen beholder: blå, og sort under grænsen. Andre beholdere: grøn, og rød under grænsen."""
    if r.get("beholder_id") == db.BEHOLDER_ID:
        return "#000000" if r["lav"] else "#4c8dff"
    return "#e5484d" if r["lav"] else "#30a46c"


def build_figure(rows):
    """Søjle pr. beholder; farven vælges af soejle_farve."""
    labels = [f'{r["hospital"]}, {r["lokale"]}' for r in rows]
    values = [r["indhold"] for r in rows]
    colors = [soejle_farve(r) for r in rows]
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors, marker_line_color="#ffffff", marker_line_width=1,
                           text=[f"{v} %" for v in values], textposition="outside",
                           hovertemplate="%{x}<br>%{y} %<extra></extra>"))
    fig.add_hline(y=db.LAV_GRAENSE, line_dash="dash", line_color="#f5a524",
                  annotation_text=f"Lav ({db.LAV_GRAENSE} %)", annotation_position="top left")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG,
                      yaxis=dict(title="Fyldning (%)", range=[0, 110]),
                      xaxis=dict(title=None), margin=dict(t=30))
    return fig


def build_stat_figure(rows):
    """Én søjle pr. dag: blå = godkendte gnidninger, orange = ikke godkendte. Hover viser andelen i procent."""
    dage = [r["dag"] for r in rows]
    godkendte = [r["godkendte"] for r in rows]
    ikke = [r["antal"] - r["godkendte"] for r in rows]
    andele = [r["andel"] for r in rows]
    fig = go.Figure()
    fig.add_bar(x=dage, y=godkendte, name="Godkendt", marker_color="#4c8dff", customdata=andele,
                hovertemplate="%{x}<br>Godkendt: %{y} (%{customdata} %)<extra></extra>")
    fig.add_bar(x=dage, y=ikke, name="Ikke godkendt", marker_color="#f5a524",
                hovertemplate="%{x}<br>Ikke godkendt: %{y}<extra></extra>")
    fig.update_layout(template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG, barmode="stack",
                      yaxis=dict(title="Antal gnidninger", dtick=1), xaxis=dict(title=None, type="category"),
                      legend=dict(orientation="h", y=1.12), margin=dict(t=40))
    return fig


@app.route("/")
def index():
    rows = db.latest_levels()
    graph_json = json.dumps(build_figure(rows), cls=PlotlyJSONEncoder)
    stat_rows = db.godkendelse_pr_dag()
    stat_json = json.dumps(build_stat_figure(stat_rows), cls=PlotlyJSONEncoder) if stat_rows else None
    return render_template("bar.html", graphJSON=graph_json, statJSON=stat_json, rows=rows)


def require_key():
    """Kræver headeren  Authorization: Bearer <token>  og sammenligner tokenet med API_KEY."""
    schema, _, token = request.headers.get("Authorization", "").partition(" ")
    if schema.lower() != "bearer" or not API_KEY or not hmac.compare_digest(token.encode(), API_KEY.encode()):
        abort(401)


@app.route("/api/status")
def api_status():
    require_key()
    return jsonify(db.latest_levels())


@app.route("/api/historik/<int:beholder_id>")
def api_historik(beholder_id):
    require_key()
    return jsonify(db.level_history(beholder_id))


@app.route("/api/statistik/<int:beholder_id>")
def api_statistik(beholder_id):
    """Gnidninger pr. dag fra den gemte procedure godkendelse_pr_dag."""
    require_key()
    return jsonify(db.godkendelse_pr_dag(beholder_id))


@app.route("/api/travle-dage/<int:beholder_id>")
def api_travle_dage(beholder_id):
    """Dage med mindst ?min= gnidninger (GROUP BY + HAVING). Standard: 5."""
    require_key()
    min_antal = request.args.get("min", default=5, type=int)
    if min_antal < 1:
        abort(400)
    return jsonify(db.travle_dage(min_antal, beholder_id))


if __name__ == "__main__":
    db.init()      # opretter tabeller og den gemte procedure, hvis de mangler (kan køres flere gange)
    cert, key = os.getenv("WEB_CERT"), os.getenv("WEB_KEY")
    ssl_context = (cert, key) if cert and key else None
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), ssl_context=ssl_context)
