import io
from datetime import date

import gspread
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(
    page_title="Dükkan Kasa & Gelir-Gider",
    page_icon="🏪",
    layout="wide",
)

KATEGORILER = [
    "Mal Alımı / Toptancı",
    "Kira & Stopaj",
    "Faturalar (Elektrik/Su/İnternet)",
    "Yol & Yemek",
    "Personel / Yevmiye",
    "Ambalaj & Sarf Malzemesi",
    "Kurye & Temizlik",
    "Diğer",
]


# --- ŞİFRE KONTROLÜ ---
def sifre_kontrol():
    if "giris_yapildi" not in st.session_state:
        st.session_state.giris_yapildi = False

    if st.session_state.giris_yapildi:
        return True

    st.markdown("## 🔒 Dükkan Kasa Girişi")
    sifre = st.text_input("Giriş Şifresi:", type="password")
    if st.button("Giriş Yap", type="primary"):
        if sifre == st.secrets["app_password"]:
            st.session_state.giris_yapildi = True
            st.rerun()
        else:
            st.error("Şifre hatalı.")
    return False


if not sifre_kontrol():
    st.stop()


# --- GOOGLE SHEETS BAĞLANTISI ---
@st.cache_resource
def sheets_baglan():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=scopes
    )
    client = gspread.authorize(creds)
    return client.open_by_url(st.secrets["sheet_url"]).sheet1


ws = sheets_baglan()


def verileri_getir():
    kayitlar = ws.get_all_records()
    if not kayitlar:
        return pd.DataFrame()
    df = pd.DataFrame(kayitlar)
    for col in ["nakit", "kart", "havale", "gider"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    df["id"] = pd.to_numeric(df["id"], errors="coerce").fillna(0).astype(int)
    df["tarih"] = df["tarih"].astype(str)
    df["toplam_ciro"] = df["nakit"] + df["kart"] + df["havale"]
    df["net_kasa"] = df["toplam_ciro"] - df["gider"]
    return df.sort_values(["tarih", "id"], ascending=[False, False])


def kayit_ekle(tarih, nakit, kart, havale, gider, kategori, aciklama):
    df_mevcut = verileri_getir()
    yeni_id = 1 if df_mevcut.empty else int(df_mevcut["id"].max()) + 1
    ws.append_row([yeni_id, tarih, nakit, kart, havale, gider, kategori, aciklama])


def kayit_sil(kayit_id):
    tum_degerler = ws.get_all_values()
    for idx, satir in enumerate(tum_degerler[1:], start=2):
        if satir and str(satir[0]) == str(kayit_id):
            ws.delete_rows(idx)
            return True
    return False


def tl(deger):
    return f"{deger:,.0f} TL".replace(",", ".")


def excel_olustur(df):
    export_df = df[
        ["tarih", "nakit", "kart", "havale", "toplam_ciro", "gider", "net_kasa", "kategori", "aciklama"]
    ].copy()
    export_df.columns = [
        "Tarih",
        "Nakit (TL)",
        "Kart/POS (TL)",
        "Havale (TL)",
        "Toplam Ciro (TL)",
        "Gider (TL)",
        "Net Kasa (TL)",
        "Gider Kategorisi",
        "Açıklama",
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="Kasa_Hareketleri")
    return buf.getvalue()


# --- YAN MENÜ ---
with st.sidebar:
    st.markdown("## 🏪 Dükkan Kasa & Gelir-Gider")
    sayfa = st.radio(
        "MENÜ",
        ["Günlük Kasa & Giriş", "Aylık Özet & Kâr-Zarar", "Tüm Kayıtlar & Silme"],
        label_visibility="collapsed",
    )

    st.divider()
    st.markdown("### 📝 Yeni Giriş Ekle")
    with st.form("kasa_formu", clear_on_submit=True):
        g_tarih = st.date_input("Tarih", value=date.today())
        g_nakit = st.number_input("Nakit Ciro (TL):", min_value=0.0, step=100.0, format="%.0f")
        g_kart = st.number_input("POS / Kart (TL):", min_value=0.0, step=100.0, format="%.0f")
        g_havale = st.number_input("Havale / Diğer (TL):", min_value=0.0, step=100.0, format="%.0f")
        g_gider = st.number_input("Bugünkü Gider (TL):", min_value=0.0, step=50.0, format="%.0f")
        g_kategori = st.selectbox("Gider Kategorisi:", KATEGORILER)
        g_aciklama = st.text_input("Açıklama:", placeholder="Örn: Toptancı alımı & yemek")
        kaydet = st.form_submit_button("💾 Kaydet ve Kasayı Güncelle", use_container_width=True, type="primary")

        if kaydet:
            if (g_nakit + g_kart + g_havale + g_gider) == 0:
                st.warning("En az bir tutar girmelisin.")
            else:
                kayit_ekle(
                    g_tarih.strftime("%Y-%m-%d"),
                    g_nakit,
                    g_kart,
                    g_havale,
                    g_gider,
                    g_kategori,
                    g_aciklama.strip(),
                )
                st.success("Kayıt Google Sheets'e eklendi!")
                st.rerun()

df = verileri_getir()
bugun_str = date.today().strftime("%Y-%m-%d")

st.markdown("# 🏪 DÜKKAN KASA & GELİR-GİDER TAKİP SİSTEMİ")
st.caption(f"Günlük Ciro, Gider, Net Kasa ve Aylık Kâr-Zarar Analiz Paneli  •  {date.today().strftime('%d.%m.%Y')}")

if df.empty:
    st.info("Henüz kayıt yok. Sol taraftaki **Yeni Giriş Ekle** formundan ilk kaydı girebilirsin.")
    st.stop()

if sayfa == "Günlük Kasa & Giriş":
    bugun_df = df[df["tarih"] == bugun_str]
    b_nakit = bugun_df["nakit"].sum()
    b_kart = bugun_df["kart"].sum()
    b_havale = bugun_df["havale"].sum()
    b_ciro = bugun_df["toplam_ciro"].sum()
    b_gider = bugun_df["gider"].sum()
    b_net = b_ciro - b_gider

    bu_ay = date.today().strftime("%Y-%m")
    ay_df = df[df["tarih"].str.startswith(bu_ay)]
    ay_ciro = ay_df["toplam_ciro"].sum()
    ay_gider = ay_df["gider"].sum()
    ay_net = ay_ciro - ay_gider
    kar_marji = (ay_net / ay_ciro * 100) if ay_ciro > 0 else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("BUGÜNKÜ TOPLAM CİRO", tl(b_ciro), f"Nakit: {tl(b_nakit)} | Kart: {tl(b_kart)} | Havale: {tl(b_havale)}")
    c2.metric("BUGÜNKÜ TOPLAM GİDER", tl(b_gider), "Bugün girilen harcamalar", delta_color="inverse")
    c3.metric("BUGÜNKÜ NET KASA", tl(b_net), "Ciro − Gider (Kalan)")
    c4.metric(f"{bu_ay} NET KÂR", tl(ay_net), f"Toplam Ciro: {tl(ay_ciro)} | Marj: %{kar_marji:.1f}")

    st.divider()
    st.subheader("📅 Son Günlük Hareketler (Son 5 Gün)")
    gunluk = (
        df.groupby("tarih", as_index=False)
        .agg(
            nakit=("nakit", "sum"),
            kart=("kart", "sum"),
            havale=("havale", "sum"),
            toplam_ciro=("toplam_ciro", "sum"),
            gider=("gider", "sum"),
            net_kasa=("net_kasa", "sum"),
            aciklama=("aciklama", lambda x: ", ".join(filter(None, x))),
        )
        .sort_values("tarih", ascending=False)
    )
    son5 = gunluk.head(5).copy()
    son5["tarih"] = pd.to_datetime(son5["tarih"]).dt.strftime("%d.%m.%Y")
    son5.columns = ["Tarih", "Nakit (TL)", "Kart/POS (TL)", "Havale (TL)", "Toplam Ciro (TL)", "Günlük Gider (TL)", "Net Kasa (TL)", "Açıklama"]
    st.dataframe(son5, use_container_width=True, hide_index=True)

    g1, g2 = st.columns([3, 2])
    with g1:
        st.subheader("📈 Günlük Ciro vs. Gider Trendi")
        trend = gunluk[gunluk["tarih"].str.startswith(bu_ay)].sort_values("tarih")
        if not trend.empty:
            trend["tarih_goster"] = pd.to_datetime(trend["tarih"]).dt.strftime("%d.%m")
            fig = go.Figure()
            fig.add_bar(x=trend["tarih_goster"], y=trend["toplam_ciro"], name="Toplam Ciro", marker_color="#3B82F6")
            fig.add_scatter(x=trend["tarih_goster"], y=trend["gider"], name="Gider", mode="lines+markers", line=dict(color="#EF4444", width=3))
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=1.1))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Bu aya ait grafik verisi yok.")

    with g2:
        st.subheader("🎯 Gider Dağılımı (Bu Ay)")
        gider_df = ay_df[ay_df["gider"] > 0]
        if not gider_df.empty:
            kat = gider_df.groupby("kategori", as_index=False)["gider"].sum()
            fig_pie = px.pie(kat, names="kategori", values="gider", hole=0.55)
            fig_pie.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_pie, use_container_width=True)
        else:
            st.info("Bu ay henüz gider kaydı yok.")

    st.download_button(
        "📥 Excel Dosyası Olarak İndir (.xlsx)",
        data=excel_olustur(df),
        file_name=f"dukkan_kasa_{date.today().strftime('%Y%m%d')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

elif sayfa == "Aylık Özet & Kâr-Zarar":
    st.subheader("📊 Aylık Maliyet ve Kâr/Zarar Tablosu")
    aylar = sorted(df["tarih"].str[:7].unique(), reverse=True)
    secilen_ay = st.selectbox("Ay Seç:", aylar)
    ay_df = df[df["tarih"].str.startswith(secilen_ay)]

    toplam_ciro = ay_df["toplam_ciro"].sum()
    toplam_gider = ay_df["gider"].sum()
    net_kar = toplam_ciro - toplam_gider
    marj = (net_kar / toplam_ciro * 100) if toplam_ciro > 0 else 0
    gun_sayisi = ay_df["tarih"].nunique()
    gunluk_ort_gider = toplam_gider / gun_sayisi if gun_sayisi > 0 else 0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Toplam Aylık Ciro", tl(toplam_ciro))
    m2.metric("Toplam Aylık Gider", tl(toplam_gider), delta_color="inverse")
    m3.metric("Aylık Net Kâr / Zarar", tl(net_kar), f"Marj: %{marj:.1f}")
    m4.metric("Günlük Başa Baş (Ort. Gider)", tl(gunluk_ort_gider), f"{gun_sayisi} gün verisi")

    st.markdown("#### Kategori Bazlı Gider Özeti")
    kat_ozet = (
        ay_df[ay_df["gider"] > 0]
        .groupby("kategori", as_index=False)["gider"]
        .sum()
        .sort_values("gider", ascending=False)
    )
    if not kat_ozet.empty:
        kat_ozet["Pay (%)"] = (kat_ozet["gider"] / kat_ozet["gider"].sum() * 100).round(1)
        kat_ozet.columns = ["Gider Kategorisi", "Toplam Tutar (TL)", "Pay (%)"]
        st.dataframe(kat_ozet, use_container_width=True, hide_index=True)
    else:
        st.info("Bu ay gider kaydı bulunmuyor.")

    st.download_button(
        f"📥 {secilen_ay} Excel Raporu İndir",
        data=excel_olustur(ay_df),
        file_name=f"dukkan_kasa_{secilen_ay}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

elif sayfa == "Tüm Kayıtlar & Silme":
    st.subheader("🗂️ Tüm Kayıtlar (Hatalı Kayıt Silme)")
    goster = df[["id", "tarih", "nakit", "kart", "havale", "toplam_ciro", "gider", "net_kasa", "kategori", "aciklama"]].copy()
    goster.columns = ["ID", "Tarih", "Nakit", "Kart/POS", "Havale", "Toplam Ciro", "Gider", "Net Kasa", "Kategori", "Açıklama"]
    st.dataframe(goster, use_container_width=True, hide_index=True)

    col_a, col_b = st.columns([1, 3])
    with col_a:
        sil_id = st.number_input("Silinecek Kayıt ID:", min_value=1, step=1)
        if st.button("🗑️ Kaydı Sil", type="secondary"):
            if kayit_sil(int(sil_id)):
                st.success(f"ID {int(sil_id)} silindi.")
                st.rerun()
            else:
                st.warning("Bu ID bulunamadı.")