"""Kategori berita dan kata yang dilewati (disalin dari generator feed)."""
import re

CATS = [
    ("saham", "Saham & IHSG", ["IHSG saham hari ini", "emiten BEI"], ["IHSG"],
     r"ihsg|saham|emiten|bursa|bei\b|ipo|dividen|lq45|idx"),
    ("makro", "Rupiah & Makro", ["rupiah dolar", "Bank Indonesia suku bunga", "ekonomi Indonesia"], ["USD/IDR"],
     r"rupiah|dolar|bank indonesia|\bbi\b|inflasi|suku bunga|apbn|ekonomi|pajak|ojk|kemenkeu|cadangan devisa|neraca"),
    ("global", "Pasar Global", ["Wall Street", "bursa saham Amerika", "The Fed", "ekonomi global"], ["S&P 500", "Nasdaq"],
     r"wall street|the fed|\bfed\b|amerika|\bas\b|s&p|nasdaq|dow jones|global|china|tiongkok|jepang|eropa|trump|asia"),
    ("kripto", "Kripto", ["bitcoin kripto", "aset kripto"], ["Bitcoin", "Ethereum"],
     r"bitcoin|kripto|crypto|\bbtc\b|ethereum|\beth\b|xrp|solana|blockchain|stablecoin"),
    ("komoditas", "Emas & Komoditas", ["harga emas dunia", "harga minyak dunia", "harga komoditas"], ["Emas", "Minyak WTI"],
     r"emas|minyak|batu ?bara|nikel|\bcpo\b|sawit|komoditas|perak|tembaga|gas alam"),
]

SKIP = re.compile(r"rekomendasi|saham pilihan|layak dibeli|cuan|auto ?profit|prediksi harga|medali|porprov|sepak ?bola|"
                  r"liga|zodiak|ramalan|resep|lowongan|promo|giveaway|cek daftar|daftar harga", re.I)
