"""Autóalkatrész-nyilvántartó – Flask webalkalmazás (útvonalak, jogosultság)."""
import functools
import os

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, session, url_for)

import db
import services as s


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "fejlesztoi-kulcs-csereld-le"),
        DATABASE=os.path.join(app.root_path, "alkatresz.db"),
    )
    if config:
        app.config.update(config)
    app.teardown_appcontext(db.close_db)

    @app.template_filter("ft")
    def ft(ertek):
        return f"{int(ertek or 0):,} Ft".replace(",", " ")

    @app.template_filter("szam")
    def szam(ertek):
        return f"{int(ertek or 0):,}".replace(",", " ")

    @app.context_processor
    def globalis():
        return {"MOZGAS_TIPUSOK": s.MOZGAS_TIPUSOK}

    @app.before_request
    def felhasznalo_betolt():
        uid = session.get("uid")
        g.user = None
        if uid:
            g.user = db.get_db().execute(
                "SELECT * FROM felhasznalo WHERE id = ?", (uid,)
            ).fetchone()

    def bejelentkezve(nezet):
        @functools.wraps(nezet)
        def csomagolt(*a, **kw):
            if g.user is None:
                return redirect(url_for("login", next=request.path))
            return nezet(*a, **kw)
        return csomagolt

    def csak_admin(nezet):
        @functools.wraps(nezet)
        def csomagolt(*a, **kw):
            if g.user is None:
                return redirect(url_for("login", next=request.path))
            if g.user["szerepkor"] != "admin":
                abort(403)
            return nezet(*a, **kw)
        return csomagolt

    def listak():
        conn = db.get_db()
        return {
            "kategoriak": conn.execute("SELECT * FROM kategoria ORDER BY nev COLLATE HU").fetchall(),
            "beszallitok": conn.execute("SELECT * FROM beszallito ORDER BY nev COLLATE HU").fetchall(),
            "modellek": conn.execute(
                "SELECT * FROM jarmumodell ORDER BY marka, modell, evjarat_tol").fetchall(),
        }

    # ------------------------------------------------------------ belépés
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            try:
                user = s.bejelentkezes(db.get_db(), request.form.get("felhasznalonev"),
                                       request.form.get("jelszo"))
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
                return render_template("login.html"), 401
            session.clear()
            session["uid"] = user["id"]
            cel = request.args.get("next") or ""
            return redirect(cel if cel.startswith("/") else url_for("iranyitopult"))
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("Sikeresen kijelentkezett.", "ok")
        return redirect(url_for("login"))

    # ------------------------------------------------------- irányítópult
    @app.route("/")
    @bejelentkezve
    def iranyitopult():
        conn = db.get_db()
        return render_template(
            "iranyitopult.html",
            ossz=s.osszesito(conn),
            alacsony=s.alkatresz_keres(conn, csak_alacsony=True)[:8],
            mozgasok=s.mozgasnaplo(conn, limit=6),
        )

    # --------------------------------------------------------- alkatrészek
    @app.route("/alkatreszek")
    @bejelentkezve
    def alkatresz_lista():
        conn = db.get_db()
        f = request.args
        talalatok = s.alkatresz_keres(
            conn, f.get("q", ""), f.get("kategoria") or None, f.get("modell") or None,
            csak_alacsony=bool(f.get("alacsony")), inaktiv_is=bool(f.get("inaktiv")),
        )
        return render_template("alkatresz_lista.html", talalatok=talalatok, f=f, **listak())

    @app.route("/alkatreszek/uj", methods=["GET", "POST"])
    @bejelentkezve
    def alkatresz_uj():
        conn = db.get_db()
        adat = {}
        if request.method == "POST":
            adat = request.form.to_dict()
            adat["modellek"] = request.form.getlist("modellek")
            try:
                uj_id = s.alkatresz_letrehoz(conn, adat, g.user["id"], adat.get("nyito_keszlet") or 0)
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
                return render_template("alkatresz_urlap.html", adat=adat, uj=True, **listak()), 400
            flash("Az alkatrész rögzítése sikeres.", "ok")
            return redirect(url_for("alkatresz_reszlet", alkatresz_id=uj_id))
        return render_template("alkatresz_urlap.html", adat=adat, uj=True, **listak())

    @app.route("/alkatreszek/<int:alkatresz_id>")
    @bejelentkezve
    def alkatresz_reszlet(alkatresz_id):
        conn = db.get_db()
        alk = s.alkatresz_lekerd(conn, alkatresz_id) or abort(404)
        return render_template(
            "alkatresz_reszlet.html", a=alk,
            modellek=s.alkatresz_modellek(conn, alkatresz_id),
            mozgasok=s.mozgasnaplo(conn, alkatresz_id=alkatresz_id, limit=20),
        )

    @app.route("/alkatreszek/<int:alkatresz_id>/szerkeszt", methods=["GET", "POST"])
    @bejelentkezve
    def alkatresz_szerkeszt(alkatresz_id):
        conn = db.get_db()
        alk = s.alkatresz_lekerd(conn, alkatresz_id) or abort(404)
        if request.method == "POST":
            adat = request.form.to_dict()
            adat["modellek"] = request.form.getlist("modellek")
            try:
                s.alkatresz_modosit(conn, alkatresz_id, adat)
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
                return render_template("alkatresz_urlap.html", adat=adat, uj=False,
                                       a=alk, **listak()), 400
            flash("A módosítások mentve.", "ok")
            return redirect(url_for("alkatresz_reszlet", alkatresz_id=alkatresz_id))
        adat = dict(alk)
        adat["modellek"] = [str(m["id"]) for m in s.alkatresz_modellek(conn, alkatresz_id)]
        return render_template("alkatresz_urlap.html", adat=adat, uj=False, a=alk, **listak())

    @app.route("/alkatreszek/<int:alkatresz_id>/torol", methods=["POST"])
    @csak_admin
    def alkatresz_torles(alkatresz_id):
        eredmeny = s.alkatresz_torol(db.get_db(), alkatresz_id)
        if eredmeny == "torolve":
            flash("Az alkatrész törölve.", "ok")
            return redirect(url_for("alkatresz_lista"))
        flash("Az alkatrésznek van készletmozgása, ezért inaktiválva lett (a napló megmarad).", "ok")
        return redirect(url_for("alkatresz_reszlet", alkatresz_id=alkatresz_id))

    @app.route("/alkatreszek/<int:alkatresz_id>/aktival", methods=["POST"])
    @csak_admin
    def alkatresz_aktivalas(alkatresz_id):
        s.alkatresz_aktival(db.get_db(), alkatresz_id)
        flash("Az alkatrész újra aktív.", "ok")
        return redirect(url_for("alkatresz_reszlet", alkatresz_id=alkatresz_id))

    # ------------------------------------------------------- készletmozgás
    @app.route("/mozgas/uj", methods=["GET", "POST"])
    @bejelentkezve
    def mozgas_uj():
        conn = db.get_db()
        alkatreszek = s.alkatresz_keres(conn)
        adat = {"alkatresz_id": request.args.get("alkatresz_id", ""),
                "tipus": request.args.get("tipus", "BE")}
        if request.method == "POST":
            adat = request.form.to_dict()
            try:
                uj = s.keszletmozgas_rogzit(
                    conn, int(adat.get("alkatresz_id") or 0), adat.get("tipus"),
                    adat.get("mennyiseg"), g.user["id"], adat.get("megjegyzes"))
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
                return render_template("mozgas_urlap.html", adat=adat,
                                       alkatreszek=alkatreszek), 400
            flash(f"Készletmozgás rögzítve. Új készlet: {uj} db.", "ok")
            return redirect(url_for("alkatresz_reszlet", alkatresz_id=adat["alkatresz_id"]))
        return render_template("mozgas_urlap.html", adat=adat, alkatreszek=alkatreszek)

    @app.route("/mozgasok")
    @bejelentkezve
    def mozgas_lista():
        f = request.args
        sorok = s.mozgasnaplo(db.get_db(), tipus=f.get("tipus"),
                              datum_tol=f.get("tol"), datum_ig=f.get("ig"))
        return render_template("mozgas_lista.html", sorok=sorok, f=f)

    # ---------------------------------------------------------- beszállítók
    @app.route("/beszallitok", methods=["GET", "POST"])
    @bejelentkezve
    def beszallito_lista():
        conn = db.get_db()
        szerk_id = request.args.get("szerk", type=int)
        adat = {}
        if szerk_id:
            sor = conn.execute("SELECT * FROM beszallito WHERE id=?", (szerk_id,)).fetchone()
            adat = dict(sor) if sor else {}
        if request.method == "POST":
            if g.user["szerepkor"] != "admin":
                abort(403)
            adat = request.form.to_dict()
            try:
                s.beszallito_ment(conn, adat, int(adat["id"]) if adat.get("id") else None)
                flash("Beszállító mentve.", "ok")
                return redirect(url_for("beszallito_lista"))
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
        sorok = conn.execute(
            """SELECT b.*, COUNT(a.id) AS tetelek FROM beszallito b
               LEFT JOIN alkatresz a ON a.beszallito_id = b.id GROUP BY b.id ORDER BY b.nev COLLATE HU"""
        ).fetchall()
        return render_template("beszallitok.html", sorok=sorok, adat=adat)

    @app.route("/beszallitok/<int:bid>/torol", methods=["POST"])
    @csak_admin
    def beszallito_torles(bid):
        try:
            s.beszallito_torol(db.get_db(), bid)
            flash("Beszállító törölve.", "ok")
        except s.ValidationError as e:
            flash(e.hibak[0], "hiba")
        return redirect(url_for("beszallito_lista"))

    # --------------------------------------------- kategóriák, járműmodellek
    @app.route("/torzsadatok", methods=["GET", "POST"])
    @bejelentkezve
    def torzsadatok():
        conn = db.get_db()
        if request.method == "POST":
            if g.user["szerepkor"] != "admin":
                abort(403)
            try:
                if request.form.get("mit") == "kategoria":
                    s.kategoria_ment(conn, request.form.get("nev"), request.form.get("leiras"))
                    flash("Kategória mentve.", "ok")
                else:
                    s.jarmumodell_ment(conn, request.form.to_dict())
                    flash("Járműmodell mentve.", "ok")
                return redirect(url_for("torzsadatok"))
            except s.ValidationError as e:
                for h in e.hibak:
                    flash(h, "hiba")
        kategoriak = conn.execute(
            """SELECT k.*, COUNT(a.id) AS tetelek FROM kategoria k
               LEFT JOIN alkatresz a ON a.kategoria_id = k.id GROUP BY k.id ORDER BY k.nev COLLATE HU"""
        ).fetchall()
        modellek = conn.execute(
            """SELECT m.*, COUNT(c.alkatresz_id) AS tetelek FROM jarmumodell m
               LEFT JOIN kompatibilitas c ON c.jarmumodell_id = m.id
               GROUP BY m.id ORDER BY m.marka, m.modell, m.evjarat_tol"""
        ).fetchall()
        return render_template("torzsadatok.html", kategoriak=kategoriak, modellek=modellek)

    @app.route("/kategoriak/<int:kid>/torol", methods=["POST"])
    @csak_admin
    def kategoria_torles(kid):
        try:
            s.kategoria_torol(db.get_db(), kid)
            flash("Kategória törölve.", "ok")
        except s.ValidationError as e:
            flash(e.hibak[0], "hiba")
        return redirect(url_for("torzsadatok"))

    @app.route("/modellek/<int:mid>/torol", methods=["POST"])
    @csak_admin
    def modell_torles(mid):
        s.jarmumodell_torol(db.get_db(), mid)
        flash("Járműmodell törölve.", "ok")
        return redirect(url_for("torzsadatok"))

    # ---------------------------------------------------------------- riport
    @app.route("/riport")
    @bejelentkezve
    def riport():
        conn = db.get_db()
        return render_template(
            "riport.html", ossz=s.osszesito(conn),
            kategoriak=s.keszletertek_kategoriankent(conn),
            javaslat=s.rendelesi_javaslat(conn),
        )

    @app.route("/riport/keszlet.csv")
    @bejelentkezve
    def riport_csv():
        return Response(
            s.keszlet_csv(db.get_db()), mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=keszlet.csv"},
        )

    @app.errorhandler(403)
    def tiltott(_e):
        return render_template("hiba.html", kod=403,
                               uzenet="Ehhez a művelethez adminisztrátori jogosultság szükséges."), 403

    @app.errorhandler(404)
    def nincs(_e):
        return render_template("hiba.html", kod=404, uzenet="A keresett oldal nem található."), 404

    return app


if __name__ == "__main__":
    alkalmazas = create_app()
    if not os.path.exists(alkalmazas.config["DATABASE"]):
        import seed
        seed.feltolt(alkalmazas.config["DATABASE"])
        print("Adatbázis létrehozva mintaadatokkal.")
    alkalmazas.run(debug=True)
