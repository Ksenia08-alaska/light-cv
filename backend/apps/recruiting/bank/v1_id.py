"""
Банк вопросов v1 — индонезийский язык (Bahasa Indonesia).

Порядок вариантов и баллы берутся из v1.py, здесь только тексты в том же порядке.
Если перевода нет — показывается английская версия.
Перевод рабочий: перед реальным отбором его стоит проверить носителю языка.
"""

LIKERT = ["Sangat tidak sesuai", "Agak tidak sesuai", "Netral", "Agak sesuai", "Sangat sesuai"]

TRAITS = {
    "E": "Kepercayaan diri sosial",
    "A": "Kooperatif",
    "C": "Keteraturan",
    "N": "Stabilitas emosi dalam bekerja",
    "I": "Keterbukaan terhadap ide",
}

BIGFIVE = {
    "bf1": "Saya adalah pusat perhatian dalam pergaulan.",
    "bf2": "Saya ikut merasakan perasaan orang lain.",
    "bf3": "Saya langsung menyelesaikan pekerjaan tanpa menunda.",
    "bf4": "Suasana hati saya sering berubah-ubah.",
    "bf5": "Saya memiliki imajinasi yang kaya.",
    "bf6": "Saya tidak banyak bicara.",
    "bf7": "Saya tidak terlalu tertarik dengan masalah orang lain.",
    "bf8": "Saya sering lupa mengembalikan barang ke tempatnya.",
    "bf9": "Sebagian besar waktu saya merasa tenang.",
    "bf10": "Saya tidak tertarik dengan ide-ide abstrak.",
    "bf11": "Dalam pertemuan, saya berbicara dengan banyak orang yang berbeda.",
    "bf12": "Saya bisa merasakan emosi orang lain.",
    "bf13": "Saya menyukai keteraturan.",
    "bf14": "Saya mudah merasa kesal.",
    "bf15": "Saya sulit memahami ide-ide abstrak.",
    "bf16": "Saya lebih suka berada di belakang layar.",
    "bf17": "Saya tidak terlalu tertarik pada orang lain.",
    "bf18": "Pekerjaan saya kadang berantakan.",
    "bf19": "Saya jarang merasa sedih.",
    "bf20": "Imajinasi saya tidak terlalu baik.",
}

# (вопрос, [варианты в порядке v1])
COGNITIVE = {
    "cg1": ("Lanjutkan deret: 2, 6, 12, 20, 30, …", ["40", "42", "44", "36"]),
    "cg2": ("Lanjutkan deret: 3, 5, 9, 17, 33, …", ["49", "57", "65", "66"]),
    "cg3": ("Lanjutkan deret: 81, 27, 9, 3, …", ["0", "1", "2", "1,5"]),
    "cg4": ("Lanjutkan deret huruf: A, C, E, G, …", ["H", "I", "J", "K"]),
    "cg5": ("Semua manajer proyek sudah mengikuti pelatihan. Olga sudah mengikuti pelatihan. Apakah dapat disimpulkan bahwa Olga adalah manajer proyek?",
            ["Ya", "Tidak", "Tidak dapat ditentukan"]),
    "cg6": ("Tidak ada laporan yang dikirim tanpa pemeriksaan. Laporan B sudah dikirim. Mana yang benar?",
            ["Laporan B sudah diperiksa", "Laporan B belum diperiksa", "Tidak dapat ditentukan", "Laporan B dikirim tanpa pemeriksaan"]),
    "cg7": ("4 orang menyelesaikan sebuah tugas dalam 6 hari. Berapa hari yang dibutuhkan 3 orang dengan produktivitas yang sama?",
            ["7", "8", "9", "4,5"]),
    "cg8": ("Harga naik 20%, lalu turun 20%. Dibandingkan harga awal, harganya…",
            ["tidak berubah", "lebih rendah 4%", "lebih tinggi 4%", "lebih rendah 2%"]),
    "cg9": ("Buku berhubungan dengan perpustakaan, seperti lukisan berhubungan dengan…", ["pelukis", "museum", "bingkai", "cat"]),
    "cg10": ("Termometer : suhu = timbangan : …", ["panjang", "massa", "tekanan", "waktu"]),
    "cg11": ("Ani lebih tinggi dari Budi, Budi lebih tinggi dari Citra, Citra lebih tinggi dari Dedi. Siapa yang tertinggi kedua?",
             ["Ani", "Budi", "Citra", "Dedi"]),
    "cg12": ("Dari 200 lamaran, 30% lolos tahap pertama dan setengahnya lolos tahap kedua. Berapa lamaran yang lolos tahap kedua?",
             ["15", "30", "45", "60"]),
    "cg13": ("Lanjutkan deret: 1, 1, 2, 3, 5, 8, …", ["11", "12", "13", "14"]),
    "cg14": ("Kata mana yang tidak termasuk kelompoknya?", ["persegi", "segitiga", "lingkaran", "kubus", "belah ketupat"]),
    "cg15": ("Pada hari Senin diproses 40 CV, hari Selasa 25% lebih banyak, dan hari Rabu 10 lebih sedikit daripada Selasa. Berapa CV yang diproses pada hari Rabu?",
             ["35", "40", "45", "50"]),
    "cg16": ("Jika hujan, rapat diadakan di kantor. Rapat tidak diadakan di kantor. Apa yang dapat disimpulkan?",
             ["Hujan turun", "Tidak hujan", "Tidak dapat ditentukan", "Rapat dibatalkan"]),
}

SJT = {
    "sj1": ("Seorang rekan kerja meminta bantuan mendesak, sementara tenggat Anda satu jam lagi. Apa yang Anda lakukan?",
            ["Langsung membantu, tenggat bisa digeser", "Memastikan tingkat urgensinya dan menyepakati waktu",
             "Menyarankan rekan lain yang sedang senggang", "Bilang saya sibuk dan melanjutkan pekerjaan"]),
    "sj2": ("Anda menemukan kesalahan dalam laporan yang sudah dikirim rekan kerja kepada klien. Apa yang Anda lakukan?",
            ["Memberi tahu rekan secara pribadi dan menawarkan perbaikan cepat", "Diam-diam memperbaikinya sendiri di versi berikutnya",
             "Langsung melapor kepada atasan", "Tidak ikut campur — itu bukan laporan saya"]),
    "sj3": ("Atasan memberi tugas yang kurang jelas dengan tenggat yang singkat. Apa yang Anda lakukan pertama kali?",
            ["Mengajukan pertanyaan klarifikasi dan memastikan hasil yang diharapkan", "Langsung mengerjakan sesuai pemahaman saya",
             "Menunggu sampai atasan menjelaskan sendiri", "Bertanya kepada rekan kerja apa maksudnya"]),
    "sj4": ("Klien kesal karena keterlambatan yang bukan kesalahan Anda. Bagaimana Anda menanggapinya?",
            ["Mendengarkan, mengakui masalahnya, dan menyampaikan langkah serta waktu selanjutnya", "Menjelaskan bahwa itu bukan kesalahan saya",
             "Menjanjikan apa saja asal klien tenang", "Langsung menyerahkan klien kepada atasan"]),
    "sj5": ("Anda tidak setuju dengan keputusan yang diambil tim. Apa yang Anda lakukan?",
            ["Menyampaikan argumen dan data, lalu menjalankan keputusan akhir", "Menjalankannya tanpa berkata apa-apa",
             "Mengerjakannya dengan cara saya sendiri", "Membahasnya nanti secara pribadi dengan atasan"]),
    "sj6": ("Anda sadar tidak akan selesai tepat waktu. Apa yang Anda lakukan?",
            ["Memberi tahu pihak terkait lebih awal dengan perkiraan baru dan beberapa pilihan", "Lembur semalaman tanpa memberi tahu siapa pun",
             "Menyerahkan pekerjaan yang belum lengkap tepat waktu tanpa memberi tahu", "Menyerahkan sebagian tepat waktu dengan catatan jujur tentang sisanya"]),
    "sj7": ("Tim Anda mulai memakai alat baru yang belum Anda kuasai. Apa yang Anda lakukan?",
            ["Mempelajari dokumentasi dan berlatih, bertanya jika mengalami kesulitan", "Menunggu pelatihan resmi",
             "Tetap bekerja dengan cara lama", "Meminta rekan kerja mengerjakan bagian itu untuk saya"]),
    "sj8": ("Atasan memberi Anda umpan balik yang kritis. Bagaimana reaksi Anda?",
            ["Meminta contoh konkret dan menyepakati apa yang perlu diperbaiki", "Membela keputusan saya",
             "Menerimanya tanpa berkata apa-apa", "Bertanya kepada rekan kerja apakah kritik itu adil"]),
}

MOTIVATION = {
    "mv1": ("Kapan Anda siap mulai bekerja?", ["Segera", "Dalam 2 minggu", "Dalam satu bulan", "Lebih dari satu bulan lagi"]),
    "mv2": ("Apakah format dan jadwal kerja dalam deskripsi sesuai untuk Anda?", ["Ya, sepenuhnya", "Sebagian besar ya", "Perlu dibicarakan", "Tidak"]),
}

OPEN = {
    "op1": "Ceritakan tentang tugas atau proyek yang Anda banggakan: apa yang Anda lakukan secara pribadi, bagaimana caranya, dan apa hasilnya?",
    "op2": "Mengapa peran ini menarik bagi Anda dan apa yang Anda harapkan dari tiga bulan pertama bekerja?",
}
