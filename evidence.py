SIGNS = {
    "face": "Wajah bengkak",
    "fluid": "Mata berair atau hidung berlendir",
    "cough": "Batuk atau bersin",
    "breath": "Sulit bernapas",
    "nodule": "Bintil pada kulit",
    "scab": "Keropeng pada kulit",
    "neck": "Leher terpuntir",
    "paralysis": "Kelumpuhan",
    "appetite": "Nafsu makan menurun",
    "lethargy": "Lesu",
}
DETECTOR = {
    "Torticollis": "neck",
    "Oculonasal Discharge": "fluid",
    "Facial Swelling": "face",
    "Cutaneous Nodules": "nodule",
    "Scab Formation": "scab",
}
GUIDANCE = "https://www.aphis.usda.gov/livestock-poultry-disease/avian/defend-the-flock/how-to-spot-sickness"



PAPERS = {
    "KOR": {
        "name": "Koriza infeksius (snot)",
        "citation": "Guo dkk. (2022)",
        "journal": "Poultry Science",
        "location": "Tabel 1 dan Gambar 2, hlm. 2–3",
        "title": "Pathogenicity and innate response to Avibacterium paragallinarum in chickens",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8591499/",
        "doi": "10.1016/j.psj.2021.101523",
        "anchors": ["face", "fluid"],
        "passages": [
            (["face", "fluid"], "Guo dan timnya mencatat pembengkakan wajah, keluarnya cairan dari hidung, dan mata berair pada ayam dengan koriza."),
            (["face", "fluid", "appetite"], "Dalam penelitian Guo dan timnya, ayam dengan koriza juga mengalami penurunan asupan pakan dan minum. Peneliti menilai perubahan di sekitar wajah, mata, dan hidung."),
        ],
        "limit": "Cairan pada mata atau hidung juga dapat muncul pada gangguan pernapasan lain.",
    },
    "IB": {
        "name": "Bronkitis infeksius",
        "citation": "Khataby dkk. (2016)",
        "journal": "BMC Veterinary Research",
        "location": "Clinical signs and gross pathological findings, hlm. 2",
        "title": "Assessment of pathogenicity and tissue distribution of infectious bronchitis virus strains (Italy 02 genotype) isolated from moroccan broiler chickens",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4898447/",
        "doi": "10.1186/s12917-016-0711-y",
        "anchors": ["cough", "breath", "fluid"],
        "passages": [
            (["cough", "breath"], "Khataby dan timnya melaporkan batuk, bersin, napas berbunyi, dan kesulitan bernapas pada anak ayam dalam studi bronkitis infeksius."),
            (["fluid", "cough", "breath"], "Selain batuk dan gangguan napas, sebagian anak ayam yang diteliti Khataby dan timnya sempat mengalami mata berair serta keluar cairan dari hidung."),
        ],
        "limit": "Tanda pernapasan saja tidak dapat membedakan bronkitis dari infeksi lain.",
    },
    "POX": {
        "name": "Cacar unggas bentuk kulit",
        "citation": "Elshwihdi dkk. (2025)",
        "journal": "Open Veterinary Journal",
        "location": "Abstrak dan pembahasan, hlm. 2127 dan 2132",
        "title": "Molecular characterization of fowl and pigeon pox viruses: A recent outbreak in Libya",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12184477/",
        "doi": "10.5455/OVJ.2025.v15.i5.31",
        "anchors": ["nodule", "scab"],
        "passages": [
            (["nodule"], "Elshwihdi dan timnya melaporkan bintil menyerupai kutil pada kulit ayam yang terkena cacar unggas. Lokasinya antara lain di jengger, pial, dan sekitar mata."),
            (["scab"], "Pada kasus cacar unggas yang diteliti Elshwihdi dan timnya, keropeng terlihat di bagian tubuh yang tidak tertutup bulu, termasuk di sekitar kepala."),
            (["nodule", "scab"], "Dalam laporan kasus dari Libya, Elshwihdi dan timnya menemukan dua jenis perubahan kulit pada unggas yang terkena cacar, yaitu bintil menyerupai kutil dan keropeng."),
        ],
        "limit": "Tampilan permukaan kulit saja belum cukup untuk memastikan penyebab lesi.",
    },
    "ND": {
        "name": "Tetelo (Newcastle disease)",
        "citation": "Etriwati dkk. (2017)",
        "journal": "Veterinary World",
        "location": "Clinical symptoms, hlm. 1068",
        "title": "Pathology and immunohistochemistry study of Newcastle disease field case in chicken in Indonesia",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC5639105/",
        "doi": "10.14202/vetworld.2017.1066-1071",
        "anchors": ["neck", "paralysis"],
        "passages": [
            (["neck", "paralysis"], "Pada kasus tetelo di Jawa Barat, Etriwati dan timnya mencatat gangguan saraf berupa leher terpuntir (tortikolis) dan kelumpuhan."),
            (["neck", "paralysis", "lethargy", "appetite"], "Dalam studi lapangan di Jawa Barat, Etriwati dan timnya melaporkan leher terpuntir dan kelumpuhan. Ayam yang diperiksa juga tampak lesu dan kurang nafsu makan."),
        ],
        "limit": "Satu foto hanya menangkap postur sesaat. Dokter hewan perlu memeriksa apakah ada gangguan gerak.",
    },
}


def lookup(positive):
    candidates = []
    for code, paper in PAPERS.items():
        if positive.isdisjoint(paper["anchors"]):
            continue
        relevant = set().union(*(keys for keys, _ in paper["passages"])) & positive

        options = [body for keys, body in paper["passages"] if relevant.issubset(keys)]
        if not options:
            raise ValueError(f"Ringkasan belum mencakup kombinasi tanda untuk {code}.")
        candidates.append({
            "code": code,
            "matches": [key for key in SIGNS if key in relevant],
            "options": options,
        })
    return sorted(candidates, key=lambda row: -len(row["matches"]))



RESEARCH_PAPERS = [
    {
        "topic": "Ciri visual di sekitar kepala ayam",
        "citation": "Guo dkk. (2025)",
        "title": "DOSA-YOLO: Improved Model Research for the Detection of Common Chicken Diseases Using Phenotypic Features",
        "journal": "Agriculture",
        "volume": "15(19), 1996",
        "url": "https://www.mdpi.com/2077-0472/15/19/1996",
        "pdf": "https://mdpi-res.com/d_attachment/agriculture/agriculture-15-01996/article_deploy/agriculture-15-01996-v2.pdf",
        "doi": "10.3390/agriculture15191996",
        "summary": "Guo dan timnya menyusun 8.052 gambar dari berbagai sudut untuk melatih dan menguji DOSA-YOLO. Mereka menandai area jengger, mata dan pial. Jeruji kandang, foto buram dan latar yang ramai masih menyulitkan deteksi. Hasil penelitian ini berlaku untuk model dan data yang mereka uji."
    },
    {
        "topic": "Deteksi pada cahaya redup dan pandangan terhalang",
        "citation": "Pan dkk. (2025)",
        "title": "Occlusion-Aware Caged Chicken Detection Based on Multi-Scale Edge Information Extractor and Context Fusion",
        "journal": "Animals",
        "volume": "15(18), 2669",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12466498/",
        "pdf": "https://mdpi-res.com/d_attachment/animals/animals-15-02669/article_deploy/animals-15-02669.pdf",
        "doi": "10.3390/ani15182669",
        "summary": "Pan dan timnya menandai kepala dan leher dalam satu kotak. Chicken-YOLO lebih baik daripada model pembanding dalam menemukan ayam saat cahaya redup atau bagian tubuh tertutup. Ketepatan pengenalan gejala memerlukan pengujian terpisah."
    },
    {
        "topic": "Data foto dari kandang komersial",
        "citation": "Boniche dkk. (2026)",
        "title": "PIO, A Large-Scale Dataset for Broiler Chicken Detection under Real Poultry Farming Conditions",
        "journal": "Scientific Data",
        "volume": "13, 801",
        "url": "https://www.nature.com/articles/s41597-026-07114-5",
        "pdf": "https://www.nature.com/articles/s41597-026-07114-5.pdf",
        "doi": "10.1038/s41597-026-07114-5",
        "summary": "Koleksi PIO memuat 1.487 gambar dengan 327.289 penandaan posisi ayam pedaging. Foto mencakup perbedaan umur, pencahayaan dan kepadatan kandang. Kotak penanda dapat dipakai untuk menguji lokasi ayam, tetapi tidak menyediakan label penyakit."
    },
    {
        "topic": "Gerakan kecil di sekitar paruh",
        "citation": "Tang dkk. (2026)",
        "title": "Lightweight multiscale behavior recognition for caged laying hens using an enhanced YOLOv8 framework",
        "journal": "Scientific Reports",
        "volume": "16, 14936",
        "url": "https://www.nature.com/articles/s41598-026-43523-7",
        "pdf": "https://www.nature.com/articles/s41598-026-43523-7.pdf",
        "doi": "10.1038/s41598-026-43523-7",
        "summary": "Pada data Lukou, model berbasis YOLOv8n lebih mudah mengenali ayam yang sedang makan daripada yang bernapas dengan paruh terbuka. Perbedaan ini menunjukkan pentingnya mengukur kinerja untuk setiap perilaku. Foto paruh terbuka saja belum menjelaskan penyebabnya."
    },
    {
        "topic": "Memisahkan bentuk tiap ayam pada citra",
        "citation": "Yu dkk. (2023)",
        "title": "Leveraging SOLOv2 model to detect heat stress of poultry in complex environments",
        "journal": "Frontiers in Veterinary Science",
        "volume": "9, 1062559",
        "url": "https://www.frontiersin.org/journals/veterinary-science/articles/10.3389/fvets.2022.1062559/full",
        "pdf": "https://www.frontiersin.org/journals/veterinary-science/articles/10.3389/fvets.2022.1062559/pdf",
        "doi": "10.3389/fvets.2022.1062559",
        "summary": "Peneliti menggunakan segmentasi untuk membedakan area tubuh tiap ayam dari latar kandang. Mereka menilai perubahan posisi sayap dan paruh yang berkaitan dengan stres panas. Karena kondisi lingkungan penelitian terkendali, penggunaan di kandang lain masih perlu diuji."
    },
    {
        "topic": "Kecepatan dan ketelitian deteksi perilaku",
        "citation": "Wang dkk. (2023)",
        "title": "Application of deep learning methods in behavior recognition of laying hens",
        "journal": "Frontiers in Physics",
        "volume": "11, 1139976",
        "url": "https://www.frontiersin.org/journals/physics/articles/10.3389/fphy.2023.1139976/full",
        "pdf": "https://www.frontiersin.org/journals/physics/articles/10.3389/fphy.2023.1139976/pdf",
        "doi": "10.3389/fphy.2023.1139976",
        "summary": "Peneliti membandingkan empat model untuk mengenali ayam petelur yang berdiri, berbaring, makan atau merapikan bulu. YOLOv5 memproses gambar paling cepat pada perangkat uji, sedangkan Faster R-CNN memperoleh skor tertinggi untuk aktivitas makan. Kecepatan pada ponsel perlu diukur tersendiri."
    },
    {
        "topic": "Lama kunjungan ke tempat pakan",
        "citation": "Nasiri dkk. (2023)",
        "title": "Estimating the Feeding Time of Individual Broilers via Convolutional Neural Network and Image Processing",
        "journal": "Animals",
        "volume": "13(15), 2428",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10416955/",
        "pdf": "https://mdpi-res.com/d_attachment/animals/animals-13-02428/article_deploy/animals-13-02428.pdf",
        "doi": "10.3390/ani13152428",
        "summary": "Peneliti melacak posisi kepala ayam terhadap tempat pakan untuk memperkirakan lama makan. Mereka menguji metode itu pada tiga video berdurasi satu menit. Waktu di dekat pakan belum menunjukkan berapa banyak pakan yang dimakan seekor ayam."
    },
    {
        "topic": "Pelacakan identitas ayam di video",
        "citation": "Siriani dkk. (2023)",
        "title": "Chicken Tracking and Individual Bird Activity Monitoring Using the BoT-SORT Algorithm",
        "journal": "AgriEngineering",
        "volume": "5(4), 1677–1693",
        "url": "https://www.mdpi.com/2624-7402/5/4/104",
        "pdf": "https://mdpi-res.com/d_attachment/agriengineering/agriengineering-05-00104/article_deploy/agriengineering-05-00104-v2.pdf",
        "doi": "10.3390/agriengineering5040104",
        "summary": "Peneliti memasangkan YOLOv8n dengan BoT-SORT untuk mengukur jarak dan kecepatan gerak ayam. Ayam yang keluar lalu kembali ke bidang kamera mendapat identitas baru. Hal ini membatasi penggunaan nomor pelacakan video untuk riwayat kesehatan per ayam."
    },
    {
        "topic": "Fusi citra dan teks",
        "citation": "Yang dkk. (2025)",
        "title": "High-Accuracy Recognition Method for Diseased Chicken Feces Based on Image and Text Information Fusion",
        "journal": "Animals",
        "volume": "15(15), 2158",
        "url": "https://www.mdpi.com/2076-2615/15/15/2158",
        "pdf": "https://www.mdpi.com/2076-2615/15/15/2158/pdf",
        "doi": "10.3390/ani15152158",
        "summary": "Model yang memadukan foto feses dengan deskripsi empat ahli peternakan mengungguli model satu masukan pada data penelitian. Deskripsi tersebut merinci tampilan feses sehingga manfaat riwayat pengamatan dari pekerja masih perlu diuji tersendiri."
    },
    {
        "topic": "Pencahayaan dan jenis kamera",
        "citation": "Elmessery dkk. (2023)",
        "title": "YOLO-Based Model for Automatic Detection of Broiler Pathological Phenomena through Visual and Thermal Images in Intensive Poultry Houses",
        "journal": "Agriculture",
        "volume": "13(8), 1527",
        "url": "https://www.mdpi.com/2077-0472/13/8/1527",
        "pdf": "https://www.mdpi.com/2077-0472/13/8/1527/pdf",
        "doi": "10.3390/agriculture13081527",
        "summary": "Peneliti membandingkan tiga versi YOLO menggunakan citra visual dan termal untuk mendeteksi perubahan fisik dan perilaku ayam pedaging. Model YOLOv8 dengan citra termal memberikan hasil terbaik pada data tersebut, sehingga kinerjanya perlu diuji lagi untuk foto ponsel biasa."
    },
    {
        "topic": "Penilaian telapak kaki",
        "citation": "Louton dkk. (2022)",
        "title": "Automatic Scoring System for Monitoring Foot Pad Dermatitis in Broilers",
        "journal": "Agriculture",
        "volume": "12(2), 221",
        "url": "https://www.mdpi.com/2077-0472/12/2/221",
        "pdf": "https://www.mdpi.com/2077-0472/12/2/221/pdf",
        "doi": "10.3390/agriculture12020221",
        "summary": "Peneliti mengalibrasi skor kamera pada 200 telapak kaki ayam pedaging dan memvalidasinya pada 500 telapak kaki lain di rumah potong. Sensitivitas untuk skor visual 1 masih rendah pada kedua versi perangkat lunak, sehingga evaluasi perlu memeriksa setiap tingkat kelainan."
    },
    {
        "topic": "Fusi citra tubuh dan jengger",
        "citation": "Xue dkk. (2026)",
        "title": "Health Status Recognition of Yellow-Feathered Broilers in Floor-Rearing Environments via Whole-Body and Comb Feature Fusion",
        "journal": "Animals",
        "volume": "16(16), 2559",
        "url": "https://www.mdpi.com/2076-2615/16/16/2559",
        "pdf": "https://www.mdpi.com/2076-2615/16/16/2559/pdf",
        "doi": "10.3390/ani16162559",
        "summary": "Peneliti menggabungkan ciri seluruh tubuh dan jengger serta menguji kondisi ketika hanya satu bagian terlihat. Label menggambarkan kelainan yang tampak menurut kesepakatan ahli di satu peternakan, sehingga penerapannya di peternakan lain masih perlu divalidasi."
    },
    {
        "topic": "Postur dan pengamatan berulang",
        "citation": "Fang dkk. (2024)",
        "title": "The Posture Detection Method of Caged Chickens Based on Computer Vision",
        "journal": "Animals",
        "volume": "14(21), 3059",
        "url": "https://www.mdpi.com/2076-2615/14/21/3059",
        "pdf": "https://www.mdpi.com/2076-2615/14/21/3059/pdf",
        "doi": "10.3390/ani14213059",
        "summary": "Peneliti menggunakan kamera kedalaman untuk membedakan ayam yang berdiri dan berbaring di kandang. Presisi pengenalan berbeda menurut warna bulu, dan satu foto belum menjelaskan berapa lama ayam bertahan dalam posisi yang sama."
    },
    {
        "topic": "Transfer learning pada foto feses",
        "citation": "Machuve dkk. (2022)",
        "title": "Poultry diseases diagnostics models using deep learning",
        "journal": "Frontiers in Artificial Intelligence",
        "volume": "5, 733345",
        "url": "https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2022.733345/full",
        "pdf": "https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2022.733345/pdf",
        "doi": "10.3389/frai.2022.733345",
        "summary": "Peneliti membandingkan beberapa jaringan konvolusional untuk mengelompokkan foto feses unggas dan melaporkan peningkatan akurasi setelah penyesuaian bobot model pralatih. Data uji menggunakan label lapangan sehingga hasilnya bergantung pada cara penetapan label tersebut."
    },
    {
        "topic": "Generalisasi pengenalan pose",
        "citation": "Doornweerd dkk. (2021)",
        "title": "Across-Species Pose Estimation in Poultry Based on Images Using Deep Learning",
        "journal": "Frontiers in Animal Science",
        "volume": "2, 791290",
        "url": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2021.791290/full",
        "pdf": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2021.791290/pdf",
        "doi": "10.3389/fanim.2021.791290",
        "summary": "Peneliti menguji estimasi letak titik tubuh ayam pedaging dan kalkun dari rekaman saat berjalan. Model yang dilatih dan diuji pada spesies yang sama umumnya lebih baik, sehingga penggunaan data dari spesies lain perlu diuji pada kelompok sasaran."
    },
    {
        "topic": "Pengamatan gejala di peternakan",
        "citation": "He dkk. (2022)",
        "title": "Research Progress in the Early Warning of Chicken Diseases by Monitoring Clinical Symptoms",
        "journal": "Applied Sciences",
        "volume": "12(11), 5601",
        "url": "https://www.mdpi.com/2076-3417/12/11/5601",
        "pdf": "https://www.mdpi.com/2076-3417/12/11/5601/pdf",
        "doi": "10.3390/app12115601",
        "summary": "Tinjauan ini membahas pemantauan suhu, suara, dan perilaku ayam untuk mendukung peringatan dini. Penulis mencatat keterbatasan penerapan di peternakan, sehingga tiap indikator perlu dinilai sesuai sarana dan pola kerja setempat."
    },
    {
        "topic": "Pemantauan kesehatan unggas",
        "citation": "K & Kumar (2026)",
        "title": "Artificial intelligence for poultry disease and health monitoring: a narrative review of computer vision, multimodal sensing, edge AI, and generative AI",
        "journal": "Frontiers in Animal Science",
        "volume": "7, 1980049",
        "url": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2026.1980049/full",
        "pdf": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2026.1980049/pdf",
        "doi": "10.3389/fanim.2026.1980049",
        "summary": "Tinjauan naratif atas 81 artikel memetakan pemantauan kesehatan unggas dengan citra, video, suara, dan sensor lingkungan. Perbedaan label, ketimpangan jumlah kasus antarkelas, dan sedikitnya uji lintas peternakan membatasi perbandingan hasil."
    },
    {
        "topic": "Penglihatan komputer di kandang ayam",
        "citation": "van der Eijk dkk. (2022)",
        "title": "Seeing is caring – automated assessment of resource use of broilers with computer vision techniques",
        "journal": "Frontiers in Animal Science",
        "volume": "3, 945534",
        "url": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2022.945534/full",
        "pdf": "https://www.frontiersin.org/journals/animal-science/articles/10.3389/fanim.2022.945534/pdf",
        "doi": "10.3389/fanim.2022.945534",
        "summary": "Peneliti menggunakan Mask R-CNN untuk menemukan ayam pedaging pada citra dari kandang penelitian dan komersial, lalu memetakan penggunaan fasilitas kandang. Kinerja berbeda antarzona sehingga deteksi keberadaan ayam saja belum cukup untuk menyimpulkan kondisinya."
    },
    {
        "topic": "Fusi multimodal",
        "citation": "Waqas dkk. (2024)",
        "title": "Multimodal data integration for oncology in the era of deep neural networks: a review",
        "journal": "Frontiers in Artificial Intelligence",
        "volume": "7, 1408843",
        "url": "https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2024.1408843/full",
        "pdf": "https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2024.1408843/pdf",
        "doi": "10.3389/frai.2024.1408843",
        "summary": "Tinjauan ini membedakan penggabungan data pada tingkat masukan, representasi selama pembelajaran, dan prediksi akhir. Contohnya berasal dari onkologi sehingga manfaat fusi foto dengan jawaban pekerja perlu diuji pada data ayam."
    },
    {
        "topic": "Ketahanan terhadap masukan yang hilang",
        "citation": "El Othmani & Naouali (2026)",
        "title": "PANDIA: Personalized neuro-symbolic multimodal fusion for interpretable neonatal pain assessment",
        "journal": "PLOS Digital Health",
        "volume": "5(5), e0001442",
        "url": "https://journals.plos.org/digitalhealth/article?id=10.1371/journal.pdig.0001442",
        "pdf": "https://journals.plos.org/digitalhealth/article/file?id=10.1371%2Fjournal.pdig.0001442&type=printable",
        "doi": "10.1371/journal.pdig.0001442",
        "summary": "PANDIA menggabungkan video, suara, dan sinyal fisiologis serta menguji perubahan kinerja ketika salah satu masukan tidak tersedia. Hilangnya seluruh sinyal sensor berbeda dari satu jawaban pekerja yang kosong sehingga kedua skenario memerlukan pengujian terpisah."
    },
    {
        "topic": "Pencegahan kebocoran data",
        "citation": "Tampu dkk. (2022)",
        "title": "Inflation of test accuracy due to data leakage in deep learning-based classification of OCT images",
        "journal": "Scientific Data",
        "volume": "9, 580",
        "url": "https://www.nature.com/articles/s41597-022-01618-6",
        "pdf": "https://www.nature.com/articles/s41597-022-01618-6.pdf",
        "doi": "10.1038/s41597-022-01618-6",
        "summary": "Pada tiga himpunan citra tomografi koherensi optik, pemisahan citra yang saling berkaitan ke data latih dan data uji menghasilkan estimasi kinerja yang terlalu tinggi. Prinsip ini mendukung pengelompokan foto berdasarkan identitas ayam, sedangkan besar bias pada foto kandang harus dinilai tersendiri."
    },
    {
        "topic": "Perencanaan sampel uji",
        "citation": "Monti dkk. (2024)",
        "title": "Sample size calculation for data reliability and diagnostic performance: a go-to review",
        "journal": "European Radiology Experimental",
        "volume": "8, 79",
        "url": "https://link.springer.com/article/10.1186/s41747-024-00474-w",
        "pdf": "https://link.springer.com/content/pdf/10.1186/s41747-024-00474-w.pdf",
        "doi": "10.1186/s41747-024-00474-w",
        "summary": "Artikel ini menjelaskan perencanaan ukuran sampel berdasarkan target sensitivitas atau spesifisitas, proporsi kasus menurut standar acuan, dan batas galat. Untuk foto berulang dari ayam yang sama, perhitungan awal perlu mempertimbangkan ketergantungan antarobservasi."
    },
    {
        "topic": "Pelaporan dan validasi model",
        "citation": "Collins dkk. (2024)",
        "title": "TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use regression or machine learning methods",
        "journal": "BMJ",
        "volume": "385, e078378",
        "url": "https://www.bmj.com/content/385/bmj-2023-078378",
        "pdf": "https://www.tripod-statement.org/wp-content/uploads/2019/12/TRIPOD-Abstract_AI_Paper.pdf",
        "doi": "10.1136/bmj-2023-078378",
        "summary": "TRIPOD+AI memandu pelaporan penanganan data hilang, pemilihan ambang, dan estimasi kinerja beserta interval kepercayaan. Pedoman penelitian prediksi klinis ini dapat membantu dokumentasi metode, sedangkan penetapan acuan skrining ayam tetap memerlukan dokter hewan."
    }
]
