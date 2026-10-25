import os
import sys
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QComboBox, QSpinBox, QLineEdit, QTextEdit,
    QProgressBar, QGroupBox, QFormLayout, QMessageBox, QScrollArea, QCheckBox, QTabWidget, QListWidget
)
from .core import find_tools, probe, Encoder, Cancelled
from .profiles import PROFILES, GPU_PROFILE
from .encoders import check_nvenc, GPUCapability
from .settings import ProcessingOptions, save_preset, load_preset
from .jobs import Job, QueueRunner, comparison_report
from .hardware import detect_hardware, fallback_hardware, recommend

STYLE = """
QWidget { background:#101721; color:#e6edf7; font:14px 'Segoe UI'; }
QMainWindow { background:#101721; }
QLabel#title { font-size:30px; font-weight:700; }
QLabel#eyebrow { color:#69d6bd; font-size:12px; font-weight:700; }
QLabel#muted { color:#a4b4c8; }
QGroupBox { border:1px solid #2b3a4e; border-radius:12px; margin-top:16px; padding:20px 14px 14px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:16px; padding:0 6px; color:#aebfd5; }
QPushButton { background:#24344a; border:1px solid #354963; border-radius:7px; padding:10px 16px; font-weight:600; }
QPushButton:hover { background:#324a65; }
QPushButton#primary { background:#69d6bd; color:#0a2420; border:none; }
QPushButton#primary:hover { background:#91ead5; }
QPushButton:disabled { background:#202b39; color:#657387; border-color:#2c3541; }
QLineEdit,QSpinBox,QComboBox,QTextEdit { background:#172332; border:1px solid #354963; border-radius:6px; padding:8px; selection-background-color:#316f67; }
QComboBox QAbstractItemView { background:#172332; selection-background-color:#316f67; }
QProgressBar { border:0; border-radius:6px; background:#24344a; text-align:center; min-height:24px; }
QProgressBar::chunk { background:#369b86; border-radius:6px; }
QTextEdit { font:12px 'Consolas'; }
"""

class Worker(QThread):
    progress = Signal(int, str, str)
    success = Signal(object)
    failure = Signal(str)
    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function
    def run(self):
        try:
            self.success.emit(self.function(self.progress.emit))
        except Cancelled as e:
            self.failure.emit(str(e))
        except Exception as e:
            self.failure.emit(str(e))

class Window(QMainWindow):
    def __init__(self, persist=True):
        super().__init__()
        self.setWindowTitle('Video Rip Studio • v0.3.1')
        self.resize(1120, 900)
        self.setMinimumSize(880, 650)
        self.settings = QSettings('VideoRipStudio', 'Studio') if persist else None
        self.media = None
        self.worker = None
        self.encoder = None
        self.tools = None
        self.log_path = None
        self.close_pending = False
        self.busy = False
        self.hardware_busy = True
        self.hardware = fallback_hardware()
        self.tuning = recommend(self.hardware)
        self.applying_profile = False
        self.gpu = GPUCapability(False, 'GPU desteği kontrol ediliyor…')
        self.queued = []
        self.last_report = None
        root = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(root)
        root.setMinimumHeight(940)
        self.setCentralWidget(scroll)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(12)
        eyebrow = QLabel('YEREL VİDEO ATÖLYESİ   /   v0.3.1')
        eyebrow.setObjectName('eyebrow')
        layout.addWidget(eyebrow)
        title = QLabel('Video Rip Studio')
        title.setObjectName('title')
        layout.addWidget(title)
        subtitle = QLabel('Önce kısa bir kesit dene. Kaliteyi gör, ardından tüm videoyu işle.')
        subtitle.setObjectName('muted')
        layout.addWidget(subtitle)
        top = QHBoxLayout()
        self.add = QPushButton('+  Video ekle')
        self.add.setObjectName('primary')
        self.add.clicked.connect(self.choose_video)
        help_button = QPushButton('Kurulum ve yardım')
        help_button.clicked.connect(self.help)
        top.addWidget(self.add)
        top.addStretch()
        self.update_button = QPushButton('Güncellemeleri denetle')
        self.update_button.clicked.connect(self.check_updates)
        top.addWidget(self.update_button)
        top.addWidget(help_button)
        layout.addLayout(top)
        self.tool_status = QLabel('Araçlar: PATH veya uygulama yanındaki ffmpeg klasörü kullanılır.')
        self.tool_status.setObjectName('muted')
        layout.addWidget(self.tool_status)
        self.hardware_label = QLabel('Donanım algılanıyor…')
        self.hardware_label.setWordWrap(True)
        self.hardware_label.setObjectName('muted')
        layout.addWidget(self.hardware_label)
        source = QGroupBox('01  /  KAYNAK VE ANALİZ')
        source_layout = QVBoxLayout(source)
        self.file_label = QLabel('Henüz video eklenmedi')
        self.file_label.setWordWrap(True)
        self.details = QLabel('MKV, MP4, MOV, AVI, WebM, M4V veya TS dosyası seçin.')
        self.details.setWordWrap(True)
        self.details.setObjectName('muted')
        source_layout.addWidget(self.file_label)
        source_layout.addWidget(self.details)
        layout.addWidget(source)
        options = QHBoxLayout()
        profile_box = QGroupBox('02  /  KODLAMA PROFİLİ')
        form = QFormLayout(profile_box)
        self.engine = QComboBox()
        self.engine.addItems(['CPU kalite · x265', 'GPU hız · NVIDIA NVENC'])
        self.engine.model().item(1).setEnabled(False)
        self.engine.currentIndexChanged.connect(self.mode_changed)
        form.addRow('Kodlama yöntemi', self.engine)
        self.profile = QComboBox()
        self.profile.addItems([p.label for p in PROFILES])
        self.crf = QSpinBox()
        self.crf.setRange(16,35)
        self.crf.setValue(25)
        self.profile.currentIndexChanged.connect(self.profile_changed)
        self.crf.valueChanged.connect(self.manual_changed)
        self.auto_profile = QCheckBox('Donanıma göre otomatik profil')
        self.auto_profile.setChecked(True)
        self.auto_profile.toggled.connect(self.auto_changed)
        form.addRow(self.auto_profile)
        form.addRow('CPU profili · 720p / 10-bit', self.profile)
        self.quality_label = QLabel('CRF · düşük = daha yüksek kalite')
        form.addRow(self.quality_label, self.crf)
        self.profile_note = QLabel('Donanım bilgisi bekleniyor…')
        self.profile_note.setWordWrap(True)
        self.profile_note.setObjectName('muted')
        self.profile_note.setMinimumHeight(85)
        form.addRow(self.profile_note)
        preset_row = QHBoxLayout()
        self.save_settings = QPushButton('Ayarları kaydet')
        self.load_settings = QPushButton('Ayarları yükle')
        self.save_settings.clicked.connect(self.export_preset)
        self.load_settings.clicked.connect(self.import_preset)
        preset_row.addWidget(self.save_settings)
        preset_row.addWidget(self.load_settings)
        form.addRow(preset_row)
        clip = QGroupBox('03  /  KISA TEST KESİTİ')
        clip_form = QFormLayout(clip)
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setSuffix(' sn')
        self.length = QSpinBox()
        self.length.setRange(1,300)
        self.length.setValue(30)
        self.length.setSuffix(' sn')
        clip_form.addRow('Başlangıç', self.start)
        clip_form.addRow('Süre', self.length)
        clip_note = QLabel('Öneri: hareketli veya karanlık bir sahne seç.\nCRF dosya boyutu garantisi vermez.')
        clip_note.setWordWrap(True)
        clip_note.setObjectName('muted')
        clip_form.addRow(clip_note)
        options.addWidget(profile_box, 3)
        options.addWidget(clip, 2)
        layout.addLayout(options)
        self.advanced = QTabWidget()
        self.advanced.setMinimumHeight(270)
        self.build_processing_tab()
        self.build_queue_tab()
        self.build_comparison_tab()
        self.advanced.setMaximumHeight(300)
        output_box = QGroupBox('04  /  GÜVENLİ ÇIKTI')
        output_layout = QHBoxLayout(output_box)
        default_output = str(Path.home() / 'Videos' / 'Video Rip Studio')
        self.output = QLineEdit(self.settings.value('output', default_output) if self.settings else default_output)
        self.browse_output = QPushButton('Klasör seç')
        self.browse_output.clicked.connect(self.choose_output)
        self.open_output = QPushButton('Çıktıyı aç')
        self.open_output.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.output.text())))
        output_layout.addWidget(self.output, 1)
        output_layout.addWidget(self.browse_output)
        output_layout.addWidget(self.open_output)
        layout.addWidget(output_box)
        actions = QHBoxLayout()
        self.test_button = QPushButton('Test kesiti oluştur')
        self.encode_button = QPushButton('Tüm videoyu kodla')
        self.encode_button.setObjectName('primary')
        self.cancel_button = QPushButton('İptal et')
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        self.test_button.clicked.connect(lambda: self.encode(True))
        self.encode_button.clicked.connect(lambda: self.encode(False))
        actions.addWidget(self.test_button)
        actions.addWidget(self.encode_button)
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        layout.addWidget(self.bar)
        self.status = QLabel('Hazır · Kaynak dosyanız korunur; her çıktı benzersiz adla kaydedilir.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addWidget(self.advanced)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(85)
        layout.addWidget(self.log, 1)
        log_row = QHBoxLayout()
        log_row.addWidget(QLabel('İşlem günlüğü • FFmpeg ayrıntıları çıktı klasöründeki .log dosyasında'))
        log_row.addStretch()
        log_button = QPushButton('Günlüğü aç')
        log_button.clicked.connect(self.open_log)
        log_row.addWidget(log_button)
        layout.addLayout(log_row)
        self.folder = ''
        self.update_worker = None
        self.set_busy(False)
        self.message('Video Rip Studio hazır. İlk adım: Video ekle.')
        self.hardware_worker = Worker(lambda progress: self.detect_setup(), self)
        self.hardware_worker.success.connect(self.hardware_detected)
        self.hardware_worker.failure.connect(self.hardware_failed)
        self.hardware_worker.finished.connect(self.hardware_finished)
        self.hardware_worker.start()

    def build_processing_tab(self):
        page = QWidget()
        row = QHBoxLayout(page)
        audio = QFormLayout()
        self.audio_tracks = QComboBox()
        self.audio_tracks.addItem('Tüm sesler','all')
        self.audio_tracks.addItem('Yalnız ilk ses','first')
        self.audio_tracks.addItem('Sessiz çıktı','none')
        self.audio_codec = QComboBox()
        self.audio_codec.addItem('Orijinali kopyala','copy')
        self.audio_codec.addItem('AAC · 128 kb/s · stereo','aac')
        self.audio_codec.addItem('Opus · 96 kb/s · stereo','opus')
        self.subtitles = QCheckBox('Altyazıları koru (ekler her zaman korunur)')
        self.subtitles.setChecked(True)
        audio.addRow('Ses akışları',self.audio_tracks)
        audio.addRow('Ses biçimi',self.audio_codec)
        audio.addRow(self.subtitles)
        filters = QFormLayout()
        self.denoise = QComboBox()
        self.denoise.addItem('Kapalı','none')
        self.denoise.addItem('Hafif gürültü azaltma','light')
        self.denoise.addItem('Orta gürültü azaltma','medium')
        self.sharpen = QCheckBox('Hafif keskinleştirme')
        self.deinterlace = QCheckBox('İşaretli geçmeli kareleri düzelt (BWDIF)')
        filters.addRow('Görüntü filtresi',self.denoise)
        filters.addRow(self.sharpen)
        filters.addRow(self.deinterlace)
        note = QLabel('Filtreler görüntüyü değiştirir ve yavaşlatabilir. Varsayılan kapalıdır; önce test edin.')
        note.setWordWrap(True)
        filters.addRow(note)
        row.addLayout(audio,1)
        row.addLayout(filters,1)
        self.advanced.addTab(page,'Ses ve filtreler')

    def build_queue_tab(self):
        page = QWidget()
        box = QVBoxLayout(page)
        self.queue_list = QListWidget()
        self.queue_list.setMinimumHeight(90)
        box.addWidget(self.queue_list)
        row = QHBoxLayout()
        self.queue_add = QPushButton('Kaynağı kuyruğa ekle')
        self.queue_many = QPushButton('Çoklu video ekle')
        self.queue_remove = QPushButton('Seçileni çıkar')
        self.queue_start = QPushButton('Kuyruğu başlat')
        self.queue_start.setObjectName('primary')
        self.queue_add.clicked.connect(lambda:self.enqueue_paths())
        self.queue_many.clicked.connect(self.choose_batch)
        self.queue_remove.clicked.connect(self.remove_queue_item)
        self.queue_start.clicked.connect(self.run_queue)
        for w in (self.queue_add,self.queue_many,self.queue_remove,self.queue_start):
            row.addWidget(w)
        box.addLayout(row)
        self.queue_stop_error = QCheckBox('Hata olursa kalan işleri durdur')
        box.addWidget(self.queue_stop_error)
        note=QLabel('İşler sırayla çalışır. Her iş eklenirken ayarlar sabitlenir. İptal bekleyenleri başlatmaz.')
        note.setWordWrap(True)
        box.addWidget(note)
        self.advanced.addTab(page,'İş kuyruğu')

    def build_comparison_tab(self):
        page=QWidget()
        form=QFormLayout(page)
        note=QLabel('Aynı kesitte CPU Medium, CPU Slow ve destekleniyorsa GPU NVENC denemeleri. '
            'Aynı ses / filtreler kullanılır. Rapor süre ve boyutu ölçer; görsel kalite puanı değildir.')
        note.setWordWrap(True)
        form.addRow(note)
        self.compare_cpu_quality=QSpinBox()
        self.compare_gpu_quality=QSpinBox()
        for w in (self.compare_cpu_quality,self.compare_gpu_quality):
            w.setRange(16,35)
            w.setValue(25)
        form.addRow('CPU CRF',self.compare_cpu_quality)
        form.addRow('GPU CQ · CRF ile eşdeğer değil',self.compare_gpu_quality)
        row=QHBoxLayout()
        self.compare_button=QPushButton('Aynı kesiti karşılaştır')
        self.report_button=QPushButton('Son raporu aç')
        self.compare_button.clicked.connect(self.compare_samples)
        self.report_button.clicked.connect(self.open_report)
        row.addWidget(self.compare_button)
        row.addWidget(self.report_button)
        form.addRow(row)
        self.advanced.addTab(page,'Kesit karşılaştırması')

    def processing_options(self):
        return ProcessingOptions(self.audio_tracks.currentData(),self.audio_codec.currentData(),
            self.subtitles.isChecked(),self.denoise.currentData(),self.sharpen.isChecked(),self.deinterlace.isChecked())

    def apply_options(self,options):
        for widget,value in ((self.audio_tracks,options.audio_tracks),(self.audio_codec,options.audio_codec),
                             (self.denoise,options.denoise)):
            widget.setCurrentIndex(widget.findData(value))
        self.subtitles.setChecked(options.subtitles)
        self.sharpen.setChecked(options.sharpen)
        self.deinterlace.setChecked(options.deinterlace)

    def export_preset(self):
        path,_=QFileDialog.getSaveFileName(self,'Kodlama ayarlarını kaydet','','Video Rip Studio ayarı (*.json)')
        if path:
            try:
                save_preset(path,self.current_profile(),self.crf.value(),self.processing_options(),
                            self.auto_profile.isChecked() and self.engine.currentIndex()==0)
                self.message('Ayarlar kaydedildi: '+path)
            except Exception as exc:
                self.failed(str(exc))

    def apply_preset(self,path):
        profile,quality,options,automatic=load_preset(path)
        if profile.encoder=='hevc_nvenc' and not self.gpu.available:
            raise ValueError('Bu ayar GPU gerektiriyor; NVENC bu bilgisayarda doğrulanmadı.')
        self.auto_profile.setChecked(False)
        self.engine.setCurrentIndex(1 if profile.encoder=='hevc_nvenc' else 0)
        if profile.encoder=='libx265':
            self.profile.setCurrentIndex(next(i for i,p in enumerate(PROFILES) if p.preset==profile.preset))
        self.crf.setValue(quality)
        self.apply_options(options)
        self.auto_profile.setChecked(automatic and profile.encoder=='libx265')

    def import_preset(self):
        path,_=QFileDialog.getOpenFileName(self,'Kodlama ayarlarını yükle','','Video Rip Studio ayarı (*.json)')
        if path:
            try:
                self.apply_preset(path)
                self.message('Ayarlar yüklendi: '+path)
            except Exception as exc:
                self.failed(str(exc))

    def create_job(self,source,profile=None,quality=None,start=None,length=None):
        if not self.output.text().strip():
            raise ValueError('Bir çıktı klasörü seçin.')
        tools=find_tools(self.folder)
        return Job(Path(source).absolute(),Path(self.output.text().strip()).absolute(),*tools,
                   profile or self.current_profile(),self.crf.value() if quality is None else quality,
                   self.processing_options(),start,length)

    def enqueue_paths(self,paths=None):
        try:
            if paths is None:
                if not self.media:
                    return
                paths=[self.media.path]
            jobs=[self.create_job(path) for path in paths]
            self.queued.extend({'job':job,'status':'pending'} for job in jobs)
            self.refresh_queue()
            self.set_busy(self.busy)
            self.message(f'{len(jobs)} iş ayarlarıyla kuyruğa eklendi.')
        except Exception as exc:
            self.failed(str(exc))

    def choose_batch(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Kuyruğa video ekle','','Videolar (*.mkv *.mp4 *.mov *.avi *.webm *.m4v *.ts *.mts);;Tüm dosyalar (*)')
        if paths:
            self.enqueue_paths(paths)

    def refresh_queue(self):
        self.queue_list.clear()
        labels={'pending':'Bekliyor','completed':'Tamamlandı','failed':'Hata','cancelled':'İptal'}
        for entry in self.queued:
            job=entry['job']
            self.queue_list.addItem(f"{labels.get(entry['status'],entry['status'])} • {job.source.name} • {job.profile.encoder}/{job.profile.preset} • {job.quality}")

    def remove_queue_item(self):
        index=self.queue_list.currentRow()
        if index>=0:
            self.queued.pop(index)
            self.refresh_queue()
            self.set_busy(self.busy)

    def run_queue(self):
        jobs=[entry['job'] for entry in self.queued if entry['status']=='pending']
        if not jobs or self.busy or self.hardware_busy:
            return
        runner=QueueRunner(self.tuning)
        self.encoder=runner
        stop=self.queue_stop_error.isChecked()
        self.launch(lambda progress:runner.run(jobs,progress,stop),self.queue_done)

    def queue_done(self,result):
        states={record['id']:record['status'] for record in result['records']}
        for entry in self.queued:
            entry['status']=states.get(entry['job'].id,entry['status'])
        self.refresh_queue()
        self.last_report=result['report']
        completed=sum(r['status']=='completed' for r in result['records'])
        failed=sum(r['status']=='failed' for r in result['records'])
        self.status.setText(('İptal edildi • ' if result['cancelled'] else '')+f'Kuyruk: {completed} tamamlandı, {failed} hata. Rapor: {self.last_report}')
        self.message(self.status.text())
        if completed==len(result['records']):
            self.bar.setValue(100)

    def compare_samples(self):
        if not self.media or self.busy or self.hardware_busy:
            return
        try:
            start,length=self.start.value(),self.length.value()
            jobs=[self.create_job(self.media.path,PROFILES[i],self.compare_cpu_quality.value(),start,length) for i in (0,1)]
            if self.gpu.available:
                jobs.append(self.create_job(self.media.path,GPU_PROFILE,self.compare_gpu_quality.value(),start,length))
            runner=QueueRunner(self.tuning)
            self.encoder=runner
            def run(progress):
                result=runner.run(jobs,progress)
                result['comparison']=comparison_report(result)
                return result
            self.launch(run,self.comparison_done)
        except Exception as exc:
            self.failed(str(exc))

    def comparison_done(self,result):
        self.last_report=result['comparison']
        done=sum(r['status']=='completed' for r in result['records'])
        self.status.setText(('İptal edildi • ' if result['cancelled'] else '')+f'Karşılaştırma: {done}/{len(result["records"])} çıktı. Rapor: {self.last_report}')
        self.message(self.status.text())
        if done==len(result['records']):
            self.bar.setValue(100)

    def open_report(self):
        if self.last_report and Path(self.last_report).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_report))
        else:
            self.message('Henüz rapor oluşmadı.')

    def detect_setup(self):
        hardware = detect_hardware()
        try:
            tools = find_tools(self.folder)
            gpu = check_nvenc(tools[0])
        except Exception as exc:
            gpu = GPUCapability(False,str(exc))
        return hardware, gpu

    def hardware_detected(self, result):
        hardware, self.gpu = result
        self.engine.model().item(1).setEnabled(self.gpu.available)
        self.engine.setItemData(1,self.gpu.reason,Qt.ToolTipRole)
        if not self.gpu.available and self.engine.currentIndex() == 1:
            self.engine.setCurrentIndex(0)
        self.hardware = hardware
        self.tuning = recommend(hardware)
        cores = f'{hardware.physical_cores} çekirdek / ' if hardware.physical_cores else ''
        ram = f'{hardware.ram_gb:.0f} GB RAM' if hardware.ram_gb else 'RAM bilinmiyor'
        gpu = ', '.join(hardware.gpus) or 'GPU bilgisi alınamadı'
        self.hardware_label.setText(f'{hardware.cpu} • {cores}{hardware.logical_cores} mantıksal işlemci • {ram}\nGPU: {gpu}')
        self.auto_changed(self.auto_profile.isChecked())
        self.message('Donanım: ' + self.hardware_label.text())
        self.message(self.tuning.reason)
        self.message(self.gpu.reason)
        if hardware.warning:
            self.message(hardware.warning)

    def hardware_failed(self, text):
        self.hardware_detected((fallback_hardware(), GPUCapability(False,'GPU denetimi yapılamadı.')))

    def hardware_finished(self):
        self.hardware_busy = False
        self.set_busy(self.busy)
        if self.close_pending and not self.busy:
            self.close()

    def current_profile(self):
        return GPU_PROFILE if self.engine.currentIndex() == 1 else PROFILES[self.profile.currentIndex()]

    def mode_changed(self, *args):
        self.applying_profile = True
        self.crf.setValue(self.current_profile().crf)
        self.applying_profile = False
        if self.engine.currentIndex() == 0:
            self.auto_changed(self.auto_profile.isChecked())
        self.set_busy(self.busy)
        self.update_profile_note()

    def profile_changed(self, index):
        applying = self.applying_profile
        self.applying_profile = True
        self.crf.setValue(PROFILES[index].crf)
        self.applying_profile = applying
        self.manual_changed()
        self.update_profile_note()

    def manual_changed(self, *args):
        if not self.applying_profile:
            self.auto_profile.setChecked(False)

    def auto_changed(self, enabled):
        if enabled and self.engine.currentIndex() == 0:
            self.applying_profile = True
            self.profile.setCurrentIndex(self.tuning.profile_index)
            self.crf.setValue(PROFILES[self.tuning.profile_index].crf)
            self.applying_profile = False
        self.update_profile_note()

    def update_profile_note(self):
        if self.engine.currentIndex() == 1:
            self.quality_label.setText('CQ · CRF ile eşdeğer değildir')
            self.profile_note.setText('GPU hız • NVIDIA HEVC 10-bit / P5 / VBR-CQ.\n'
                'CPU ile aynı sayı aynı kalite veya boyut demek değildir.\n'
                'Önce test kesitini izleyin. Çözme ve filtreler CPU üzerinde.')
        else:
            self.quality_label.setText('CRF · düşük = daha yüksek kalite')
            mode = 'Otomatik' if self.auto_profile.isChecked() else 'Elle seçim'
            self.profile_note.setText(f'{mode} • Donanım önerisi: {self.tuning.reason}\n'
                f'CPU: {self.tuning.pools} çalışan / {self.tuning.frame_threads} kare iş parçacığı.\n'
                '720p / 10-bit; ses ve altyazılar kopyalanır.')

    def message(self, text):
        self.log.append(datetime.now().strftime('%H:%M:%S') + '  ' + text.replace('&', '&amp;').replace('<', '&lt;'))

    def set_busy(self, busy):
        self.busy = busy
        for w in (self.add, self.profile, self.crf, self.start, self.length,
                  self.output, self.browse_output, self.auto_profile, self.engine):
            w.setEnabled(not busy)
        self.advanced.setEnabled(not busy)
        self.save_settings.setEnabled(not busy and not self.hardware_busy)
        self.load_settings.setEnabled(not busy and not self.hardware_busy)
        self.queue_add.setEnabled(not busy and not self.hardware_busy and self.media is not None)
        self.queue_many.setEnabled(not busy and not self.hardware_busy)
        self.queue_start.setEnabled(not busy and not self.hardware_busy and any(e['status']=='pending' for e in self.queued))
        self.compare_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and not self.media.hdr)
        self.engine.setEnabled(not busy and not self.hardware_busy)
        self.profile.setEnabled(not busy and self.engine.currentIndex() == 0)
        self.auto_profile.setEnabled(not busy and self.engine.currentIndex() == 0)
        self.test_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and not self.media.hdr)
        self.encode_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and not self.media.hdr)
        self.cancel_button.setEnabled(busy and self.encoder is not None)

    def launch(self, function, success):
        self.set_busy(True)
        self.worker = Worker(function, self)
        self.worker.progress.connect(self.on_progress)
        self.worker.success.connect(success)
        self.worker.failure.connect(self.failed)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def finished(self):
        self.encoder = None
        self.set_busy(False)
        if self.close_pending:
            self.close()

    def failed(self, text):
        self.bar.setRange(0,100)
        self.status.setText(text)
        self.message(text)

    def on_progress(self, value, text, log):
        self.bar.setValue(value)
        self.status.setText(text)
        self.log_path = log

    def check_updates(self):
        from .updater import check_latest
        self.update_button.setEnabled(False)
        self.update_worker = Worker(lambda progress:check_latest(),self)
        self.update_worker.success.connect(self.update_result)
        self.update_worker.failure.connect(lambda text:self.message('Güncelleme denetlenemedi: '+text))
        self.update_worker.finished.connect(self.update_finished)
        self.update_worker.start()

    def update_result(self,result):
        if self.close_pending:
            return
        if result['newer']:
            answer=QMessageBox.question(self,'Yeni sürüm',f"Yeni sürüm: {result['version']}\nGitHub indirme sayfası açılsın mı?")
            if answer==QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(result['url']))
        else:
            self.message('En güncel kararlı sürüm kullanılıyor.')

    def update_finished(self):
        self.update_button.setEnabled(True)
        if self.close_pending:
            self.close()

    def choose_video(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Video ekle', '', 'Videolar (*.mkv *.mp4 *.mov *.avi *.webm *.m4v *.ts *.mts);;Tüm dosyalar (*)')
        if path:
            self.load_video(path)

    def load_video(self, path):
        self.media = None
        self.encoder = None
        self.bar.setRange(0,0)
        self.status.setText('ffprobe ile video analiz ediliyor…')
        self.file_label.setText(path)
        self.details.setText('Analiz bekleniyor…')
        def analyze(progress):
            tools = find_tools(self.folder)
            return probe(path, tools[1]), tools
        self.launch(analyze, self.analyzed)

    def analyzed(self, result):
        self.media, self.tools = result
        m = self.media
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        self.tool_status.setText('FFmpeg hazır · ' + self.tools[0])
        self.details.setText(f'{m.width} × {m.height}  •  {m.codec.upper()} / {m.pixel_format}  •  {m.duration/60:.1f} dk  •  FPS {m.fps}\n'
                             f'{m.path.stat().st_size / 1024**2:.1f} MiB  •  {m.audio_count} ses / {m.subtitle_count} altyazı  •  ' + ('HDR: v0.3.1 desteklemiyor' if m.hdr else 'SDR'))
        self.start.setMaximum(max(0, int(m.duration)-1))
        self.start.setValue(min(60, int(m.duration * .1)))
        self.status.setText('HDR kaynak için kodlama kapalı.' if m.hdr else 'Analiz tamamlandı. Profil seçerek kısa test oluşturabilirsiniz.')
        self.message('Analiz tamamlandı: ' + str(m.path))

    def choose_output(self):
        folder = QFileDialog.getExistingDirectory(self, 'Ayrı çıktı klasörü seç', self.output.text())
        if folder:
            self.output.setText(folder)

    def encode(self, test):
        if not self.media:
            return
        if not self.output.text().strip():
            self.failed('Bir çıktı klasörü seçin.')
            return
        if self.hardware_busy or (self.engine.currentIndex() == 1 and not self.gpu.available):
            self.failed('Seçilen GPU henüz doğrulanmadı; CPU kalite seçeneğini kullanın.')
            return
        self.encoder = Encoder(self.tuning,self.processing_options())
        encoder = self.encoder
        media = self.media
        folder = self.output.text().strip()
        profile = self.current_profile()
        crf = self.crf.value()
        start = self.start.value() if test else None
        length = self.length.value() if test else None
        self.log_path = None
        self.bar.setValue(0)
        if self.settings:
            self.settings.setValue('output', folder)
        self.message(f'CPU ayarı: pools={self.tuning.pools}, frame-threads={self.tuning.frame_threads}, threads={self.tuning.threads}')
        self.message(('Test kesiti' if test else 'Tam video') + f' başlatıldı · {profile.encoder} / {profile.preset} · kalite {crf}')
        def run(progress):
            tools = find_tools(self.folder)
            return encoder.encode(media, folder, *tools, profile, crf, start, length, progress)
        self.launch(run, self.encoded)

    def encoded(self, result):
        output, log = result
        self.log_path = str(log)
        self.status.setText('Tamamlandı · ' + str(output))
        self.message('Doğrulandı: ' + str(output))
        self.message(f'Çıktı boyutu: {output.stat().st_size / 1024**2:.2f} MiB')

    def cancel(self):
        if self.encoder:
            self.encoder.cancel()
            self.cancel_button.setEnabled(False)
            self.status.setText('İptal ediliyor; yarım çıktı temizlenecek…')

    def open_log(self):
        if self.log_path and Path(self.log_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.log_path))
        else:
            self.message('Henüz bir FFmpeg günlüğü oluşmadı.')

    def help(self):
        QMessageBox.information(self, 'Kurulum ve kullanım',
            'Video Rip Studio v0.3.1\n\n'
            'FFmpeg ve ffprobe taşınabilir pakete dahildir; ayrıca kurulum gerekmez.\n'
            'CPU kalite: donanıma göre Fast / Medium / Slow x265 profili seçilir.\n'
            'GPU hız: yalnız NVIDIA HEVC 10-bit kısa kodlama testi başarılıysa açılır. '
            'Güncel ve uyumlu NVIDIA sürücüsü gerekir. AMD / Intel GPU kodlama henüz eklenmedi.\n\n'
            'Video ekleyin, çıktı klasörünü seçin ve önce 30 saniyelik test üretin. '
            'GPU CQ ve CPU CRF aynı ölçek değildir; kalite ve boyutu karşılaştırın. '
            'GPU modunda çözme ve filtreler CPU üzerinde çalışır.\n\n'
            'Çıktı MKV / HEVC 10-bit; ses ve altyazılar kopyalanır. Kaynak korunur. '
            'HDR desteklenmez. Hata halinde loga bakın; sessizce CPU moduna geçilmez.\n'
            'Ayarları JSON olarak kaydedip yükleyebilirsiniz. Ses / filtreler sekmesi isteğe bağlıdır. Kuyruk işleri ayarlarıyla sırayla çalışır; karşılaştırma aynı kesitte süre ve boyut raporu üretir. Filtreler varsayılan kapalıdır. Ayrıntılar: KULLANIM.md.')

    def closeEvent(self, event):
        if self.update_worker and self.update_worker.isRunning():
            self.close_pending = True
            event.ignore()
            return
        if self.hardware_worker.isRunning():
            self.close_pending = True
            event.ignore()
            return
        if self.worker and self.worker.isRunning():
            if self.encoder:
                answer = QMessageBox.question(self, 'Devam eden işlem', 'Kodlamayı iptal edip uygulamayı kapatmak istiyor musunuz?')
                if answer == QMessageBox.Yes:
                    self.close_pending = True
                    self.cancel()
            else:
                self.status.setText('Analiz sürüyor; tamamlandığında kapatabilirsiniz.')
            event.ignore()
        else:
            event.accept()

def load_fonts():
    # Explicit font loading also works in Windows environments without font registry access.
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'consola.ttf'):
        font = fonts / name
        if font.is_file():
            QFontDatabase.addApplicationFont(str(font))

def main():
    app = QApplication(sys.argv)
    load_fonts()
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    sys.exit(app.exec())
