"""OpenAPI contract for the public JSON endpoints."""
from flask import abort, render_template, send_from_directory


def document(teams):
    def ref(name):
        return {"$ref": "#/components/schemas/" + name}

    def obj(properties, optional=()):
        return dict(type="object", properties=properties,
                    required=[k for k in properties if k not in optional])

    def content(name):
        return {"application/json": {"schema": ref(name)}}

    def operation(title, name, description):
        return dict(summary=title, operationId=name, description=description,
                    responses={"200": dict(description="Success", content=content(name))})

    string = dict(type="string")
    number = dict(type="number")
    integer = dict(type="integer")
    mapping = dict(type="object", additionalProperties=True)
    optional_map = dict(mapping, nullable=True)
    objects = dict(type="array", items=mapping)
    strings = dict(type="array", items=string)
    team = dict(type="string", enum=teams)
    pair = dict(type="object", minProperties=2, maxProperties=2,
                additionalProperties=dict(type="number", minimum=0, maximum=1))
    request = obj(dict(team_a=team, team_b=team,
        home=dict(type="string", enum=["neutral","a","b"], default="neutral",
                  description="Home side for the experimental models."),
        toss=dict(type="string", enum=["unknown","a_bat","a_field","b_bat","b_field"],
                  default="unknown", description="Toss winner and decision.")), ("home","toss"))
    request["additionalProperties"] = False
    request["example"] = dict(team_a="Mumbai Indians", team_b="Chennai Super Kings",
                              home="neutral", toss="unknown")
    schemas = {
        "Match": request,
        "Error": obj(dict(error=string, available_teams=strings), ("available_teams",)),
        "Comparison": obj(dict(probabilities=pair, last_20_estimate=pair, five_match_rule=mapping,
            experiment=optional_map, post_toss=optional_map, data_through=dict(type="string",format="date"),
            pending_scorecards=strings)),
        "Metrics": obj(dict(model=string, test_season=integer, training=mapping,
            prospective_2027=mapping, experimental_model=optional_map, post_toss=mapping,
            five_match_rule=mapping, matches=integer, brier_score=number, last_20_brier=mapping,
            even_chance_brier_score=number, lower_is_better=dict(type="boolean"))),
        "Season": obj(dict(squads=mapping, fixtures=objects, records=objects, summary=mapping,
            updates=dict(type="array",items=dict(type="array",items={})), pending_cards=strings,
            updated=dict(type="string", format="date-time", nullable=True), training=mapping,
            missing=mapping, signature=string), ("missing","signature"))
    }
    compare = operation("Compare two teams", "Comparison",
        "Choose distinct teams. The primary estimate uses recent form. The five-match rule is separate. "
        "The post_toss field is null before the toss. This request does not save a season record. The form and API share 120 submissions per minute per server process.")
    compare["requestBody"] = dict(required=True, content=content("Match"))
    compare["responses"]["400"] = dict(description="Invalid JSON, teams, home or toss.", content=content("Error"))
    for code, message in [("413","Request body exceeds 8 KiB."), ("429","Shared submission limit reached."),
                          ("500","Unexpected server error.")]:
        compare["responses"][code] = dict(description=message, content=content("Error"))
    compare["responses"]["429"]["headers"] = {"Retry-After": {
        "description":"Seconds until a submission slot opens.", "schema":integer}}
    return dict(openapi="3.0.3", info=dict(title="IPL Match Lab API", version="1.0.0",
        description="Public cricket analytics. Requests run on this server. No API key required."),
        servers=[dict(url="/")], components=dict(schemas=schemas), paths={
            "/metrics": {"get": operation("Read evaluation metrics", "Metrics",
                "Lower Brier scores mean smaller probability errors. The even-chance reference is 0.25.")},
            "/api/season/2027": {"get": operation("Read the 2027 season tracker", "Season",
                "Returns published fixtures, squads and results. Before publication, updated is null and records are empty.")},
            "/predict": {"post": compare}})


def register(app, teams):
    @app.get("/openapi.json")
    def openapi():
        return document(teams)

    @app.get("/docs", strict_slashes=False)
    def docs():
        return render_template("docs.html")

    @app.get("/docs/assets/<filename>")
    def swagger_asset(filename):
        if filename not in ("swagger-ui.css", "swagger-ui-bundle.js"):
            abort(404)
        from swagger_ui_bundle import swagger_ui_path
        return send_from_directory(swagger_ui_path, filename)
