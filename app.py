"""AQUA-PLAN Streamlit arayüzü. Çalıştır: streamlit run app.py"""
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from aquaplan import db
from aquaplan.dil import METIN
from aquaplan.hesap import BOLGE, TOPRAK, URUN, sulama_hacmi, takvim

# Sentetik veri Haziran 2026'yı kapsar; takvim verinin bittiği günden başlar.
DEMO_BUGUN = date(2026, 7, 1)

st.set_page_config(page_title="AQUA-PLAN", page_icon="💧", layout="wide")

if "con" not in st.session_state:
    st.session_state.con = db.ornek_veriyle_kur()   # her oturuma ayrı bellek içi veritabanı
con = st.session_state.con
dil = st.sidebar.radio("Dil / Language", ["tr", "en"], horizontal=True, key="dil",
                       format_func=lambda x: "Türkçe" if x == "tr" else "English")
T = METIN[dil]
st.title("💧 AQUA-PLAN")
st.caption(T["baslik"].split(" · ")[1])

# ---------- Giriş ----------
if "kullanici" not in st.session_state:
    with st.form("giris"):
        st.subheader(T["giris"])
        uid = st.text_input(T["kullanici"], key="uid")
        pw = st.text_input(T["parola"], type="password", key="pw")
        if st.form_submit_button(T["giris_yap"]):
            k = db.giris(con, uid.strip(), pw)
            if k:
                st.session_state.kullanici = k
                st.rerun()
            st.error(T["hatali_giris"])
    st.caption(T["demo_not"])
    st.stop()

k = st.session_state.kullanici
st.sidebar.write(f"**{k['ad']}** · {T['rol']}: {T['rol_' + k['rol']]}")
if st.sidebar.button(T["cikis"]):
    del st.session_state.kullanici
    st.rerun()
sayfalar = ["panel", "takvim", "sulama", "rapor", "parseller", "veri"]
sayfa = st.sidebar.radio(T["menu"], sayfalar, format_func=lambda s: T[s], key="sayfa")

parseller = db.gorunen_parseller(con, k)
if not parseller and sayfa != "parseller":
    st.info(T["parsel_yok"])
    st.stop()
adlar = {p["id"]: p["ad"] for p in parseller}


def parsel_secici():
    return st.selectbox(T["parsel_sec"], list(adlar), format_func=adlar.get, key="parsel")


# ---------- FG-06 Panel ----------
if sayfa == "panel":
    pid = parsel_secici()
    prm = db.parametre(db.parsel(con, k, pid))
    nem = pd.DataFrame(db.nem_serisi(con, k, pid))
    sul = pd.DataFrame(db.sulamalar(con, k, pid), columns=["tarih", "sure_dk", "hacim_m3"])
    _, son = db.son_nem(con, pid)
    hacim = sulama_hacmi(prm, son) if son is not None else 0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(T["son_nem"], f"{son:.1f} %" if son is not None else "-")
    c2.metric(T["esik"], f"{prm.esik:.1f} %")
    c3.metric(T["tk"], f"{prm.tk:.1f} %")
    c4.metric(T["oneri"], f"{hacim:,.0f} m³" if hacim else "0 m³",
              T["sula"] if hacim else T["sulama_gerekmez"], delta_color="inverse" if hacim else "off")
    nem["zaman"] = pd.to_datetime(nem["zaman"])
    sul["zaman"] = pd.to_datetime(sul["tarih"]) + pd.Timedelta(hours=7)
    x = alt.X("zaman:T", title=T["tarih"])
    cizgi = alt.Chart(nem).mark_line(color="#1f77b4").encode(x, alt.Y("nem_yuzde:Q", title=T["nem"]))
    esik = alt.Chart(pd.DataFrame({"y": [prm.esik]})).mark_rule(color="#d62728", strokeDash=[6, 4]).encode(y="y:Q")
    cubuk = alt.Chart(sul).mark_bar(color="#2ca02c", opacity=0.6, size=8).encode(
        x, alt.Y("hacim_m3:Q", title=T["hacim"]), tooltip=["tarih", "sure_dk", "hacim_m3"])
    st.altair_chart(alt.layer(cizgi + esik, cubuk).resolve_scale(y="independent"), width="stretch")
    st.caption("— " + T["nem"] + " · ▮ " + T["hacim"] + " · ┄ " + T["esik"])

# ---------- FG-04 / FG-05 Takvim ----------
elif sayfa == "takvim":
    pid = parsel_secici()
    prm = db.parametre(db.parsel(con, k, pid))
    _, son = db.son_nem(con, pid)
    satirlar = takvim(prm, son, DEMO_BUGUN)
    db.onerileri_kaydet(con, pid, satirlar)
    df = pd.DataFrame(satirlar).rename(columns={"tarih": T["tarih"], "beklenen_nem": T["beklenen_nem"],
                                                "sulama": T["sula"], "onerilen_hacim_m3": T["onerilen"]})
    st.write(f"{T['son_nem']}: **{son:.1f} %** · {T['esik']}: **{prm.esik:.1f} %** · {T['tk']}: **{prm.tk:.1f} %**")
    st.dataframe(df, hide_index=True, width="stretch")

# ---------- FG-03 Sulama kaydı ----------
elif sayfa == "sulama":
    pid = parsel_secici()
    with st.form("sulama_formu"):
        t = st.date_input(T["tarih"], value=date.today())
        sure = st.number_input(T["sure"], value=60, step=10)
        hacim = st.number_input(T["hacim"], value=100.0, step=10.0)
        if st.form_submit_button(T["kaydet"]):
            try:
                db.sulama_ekle(con, k, pid, t, sure, hacim)
                st.success(T["kaydedildi"])
            except db.GirdiHatasi as e:
                st.error(str(e))
            except db.ErisimHatasi as e:
                st.error(str(e))
    st.dataframe(pd.DataFrame(db.sulamalar(con, k, pid)), hide_index=True, width="stretch")

# ---------- FG-07 Rapor ----------
elif sayfa == "rapor":
    pid = parsel_secici()
    donem = st.radio(" ", ["hafta", "ay"], format_func=T.get, horizontal=True, key="donem")
    satirlar = db.tuketim_raporu(con, k, pid, donem)
    st.dataframe(pd.DataFrame(satirlar), hide_index=True, width="stretch")
    st.write(f"**{T['toplam']}: {sum(s['toplam_hacim_m3'] for s in satirlar):,.2f} m³**")
    st.download_button(T["indir"], db.rapor_csv(satirlar), file_name=f"rapor_{adlar[pid]}_{donem}.csv",
                       mime="text/csv")

# ---------- FG-01 Parseller ----------
elif sayfa == "parseller":
    if parseller:
        st.dataframe(pd.DataFrame(parseller), hide_index=True, width="stretch")
    if k["rol"] == "danisman":
        st.info(T["yetki_yok"])
    else:
        with st.form("parsel_formu"):
            st.subheader(T["yeni_parsel"])
            ad = st.text_input(T["ad"])
            alan = st.number_input(T["alan"], value=1000.0, step=100.0)
            urun = st.selectbox(T["urun"], list(URUN))
            toprak = st.selectbox(T["toprak"], list(TOPRAK))
            bolge = st.selectbox(T["bolge"], list(BOLGE))
            if st.form_submit_button(T["kaydet"]):
                try:
                    db.parsel_ekle(con, k["id"], ad, alan, urun, toprak, bolge)
                    st.success(T["kaydedildi"])
                    st.rerun()
                except db.GirdiHatasi as e:
                    st.error(str(e))

# ---------- FG-02 Veri içe aktarma ----------
elif sayfa == "veri":
    dosya = st.file_uploader(T["csv_yukle"], type="csv")
    if dosya is not None and st.button(T["kaydet"]):
        try:
            eklenen, hatalar = db.nem_ice_aktar(con, dosya.getvalue().decode("utf-8"), set(adlar))
            st.success(f"{eklenen} {T['eklendi']}")
            if hatalar:
                st.warning(f"{len(hatalar)} {T['hatali_satir']}")
                st.dataframe(pd.DataFrame(hatalar, columns=["satir", "neden"]), hide_index=True)
        except db.GirdiHatasi as e:
            st.error(str(e))
