
from flask import Flask, render_template, request, redirect, url_for
from routes import routes_bp
from database import get_db_connection

from nitelikli_liseler import (
    init_nitelikli_liseler,
    nitelikli_lise_bp,
    son_lgs_denemesi_getir,
    nitelikli_lise_projeksiyon_hesapla,
)
from obp_liseler import init_obp_liseler, obp_lise_bp

from fonk import _float_veya_none

app = Flask(__name__)
app.register_blueprint(routes_bp)



init_nitelikli_liseler(get_db_connection, _float_veya_none)
app.register_blueprint(nitelikli_lise_bp)

init_obp_liseler(son_lgs_denemesi_getir, _float_veya_none)
app.register_blueprint(obp_lise_bp)

if __name__ == "__main__":
    app.run(debug=True, port=5000)