import sys,time,os,datetime,configparser,importlib,argparse
from functools import partial
from PyQt6.uic import loadUi
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QMessageBox,
    QMainWindow,
    QTabWidget,
    QDialog,
)
from PyQt6.QtCore import QThread,pyqtSignal,QProcess,QMutex,Qt
from PyQt6.QtGui import QIcon
import action


def resource_path(rel_path: str) -> str:
    """Return absolute path to resource, whether running from source or PyInstaller bundle."""
    if getattr(sys, 'frozen', False):
        # PyInstaller extracts files to _MEIPASS
        base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base = os.path.abspath(os.path.dirname(__file__))
    return os.path.join(base, rel_path)

#global variables
mutex = QMutex()

####################################################
#多线程
class MyThread(QThread):
    finished = pyqtSignal(int)
    def __init__(self, target=None,textBrowser=None,current_index=None):
        super().__init__()
        self.target = target
        self.textBrowser = textBrowser
        self.current_index = current_index
        self.t_start=time.time()
    
    def run(self):
        if self.target:
            self.target(self.textBrowser,self.current_index)
            self.finished.emit(self.current_index)
####################################################
#主窗口
class MainWindow(QMainWindow):
    def __init__(self,nthread,saved_adb_ports,adb_config_path):
        super().__init__()
        loadUi(resource_path('main.ui'), self)
        self.setWindowTitle(game_name+'脚本 - lisai9093')
        self.saved_adb_ports=saved_adb_ports
        self.adb_config_path=adb_config_path
        self.nthread=nthread
        self.tab=[]
        self.tabWidget = QTabWidget()
        self.workers = []  # Lazy init - create on worker thread
        self.threads = []
        self.t_start=[]
        self.isRunning=[]
        #右上角"+"按钮：运行时添加新设备页
        add_button = QPushButton('+')
        add_button.setToolTip('添加一个新设备页')
        add_button.setFixedSize(32, 26)
        add_button.clicked.connect(self.add_tab)
        self.tabWidget.setCornerWidget(add_button, Qt.Corner.TopRightCorner)
        #允许关闭设备页
        self.tabWidget.setTabsClosable(True)
        self.tabWidget.tabCloseRequested.connect(lambda index: self.close_tab(index))
        # Load worker list items asynchronously
        # For now, create a dummy worker just to get the function list
        self.template_worker = game.Worker(0)
        for i in range(self.nthread):
            self._create_tab(i)

        #self.tabWidget.currentChanged.connect(self.tab_changed)
        # Set the tab widget as the central widget
        self.setCentralWidget(self.tabWidget)
        #自动检测ADB设备
        action.init_thread_variable(nthread)

    def _create_tab(self, thread_id):
        """创建一个设备页并注册对应的线程、状态槽位。

        所有信号通过lambda捕获页面控件、调用时动态解析页号，
        这样关闭中间页后其余页的编号变化不会导致错位。"""
        tab = loadUi(resource_path('main.ui'))
        self.tab.append(tab)
        self.tabWidget.addTab(tab, f'设备{thread_id+1}：桌面版')
        tab.pushButton_start.clicked.connect(lambda *a, t=tab: self.start_stop(self.tab.index(t)))
        tab.pushButton_clear.clicked.connect(lambda *a, t=tab: self.click_clear(self.tab.index(t)))
        tab.pushButton_restart.clicked.connect(lambda *a, t=tab: self.click_restart(self.tab.index(t)))
        tab.pushButton_reset.clicked.connect(lambda *a, t=tab: self.click_reset(self.tab.index(t)))
        tab.listWidget.currentItemChanged.connect(lambda *_a, t=tab: self.click_list(self.tab.index(t)))
        tab.listWidget.itemDoubleClicked.connect(
            lambda _item, t=tab: self.start_stop(self.tab.index(t))
        )
        tab.lineEdit.returnPressed.connect(
            lambda t=tab: self.start_stop(self.tab.index(t))
        )
        #循环输入框(仅功能15绘卷使用)，默认隐藏
        tab.lineEdit_loop.setVisible(False)
        tab.label_loop.setVisible(False)
        #六道(功能16)副本/式神联动下拉，默认隐藏，选中六道时才显示
        tab.label_liudao.setVisible(False)
        tab.label_shishen.setVisible(False)
        tab.comboBox_liudao.setVisible(False)
        tab.comboBox_shishen.setVisible(False)
        for fuben in self.template_worker.LIUDAO_MAP:
            tab.comboBox_liudao.addItem(fuben)
        tab.comboBox_liudao.currentTextChanged.connect(
            lambda fuben, t=tab: self.update_liudao_shishen(t, fuben)
        )
        self.update_liudao_shishen(tab, tab.comboBox_liudao.currentText())
        tab.textBrowser.textChanged.connect(lambda t=tab: self.text_changed(self.tab.index(t)))

        #thread - DON'T initialize workers yet (too slow)
        thread = QThread()
        self.threads.append(thread)
        thread.start()  # Start empty thread
        self.workers.append(None)
        self.t_start.append(None)
        self.isRunning.append(False)
        #action里的设备状态槽位同步扩展
        action.add_thread_slot()
        #功能列表
        for item in self.template_worker.func:
            tab.listWidget.addItem(item['description'])
        return tab

    def add_tab(self, *_args):
        """点击"+"新增一个设备页，并切换到该页。"""
        thread_id = len(self.tab)
        tab = self._create_tab(thread_id)
        self.tabWidget.setCurrentIndex(thread_id)
        tab.textBrowser.append(f'已添加设备{thread_id+1}，请点击"连接ADB"选择模拟器')

    def close_tab(self, thread_id=None):
        """安全关闭一个设备页：脚本运行中或断开ADB失败时拒绝关闭。

        关闭后同步裁剪所有状态列表，并重排剩余worker的编号，
        其余设备页不受影响。"""
        if thread_id is None:
            thread_id = self.tabWidget.currentIndex()
        if thread_id < 0 or thread_id >= len(self.tab):
            return
        tab = self.tab[thread_id]
        textBrowser = tab.textBrowser
        if len(self.tab) <= 1:
            textBrowser.append('至少保留一个设备页，无法关闭')
            return
        if self.isRunning[thread_id]:
            textBrowser.append('脚本运行中，请先停止再关闭该设备页')
            return
        #已连接ADB则先断开（重置分辨率并清空槽位）
        if action.adb_enable[thread_id]:
            try:
                action.reset_resolution(self, thread_id)
            except Exception as error:
                #设备已丢失等异常也允许关闭，仅强制清空槽位
                textBrowser.append(f'断开ADB时出错（{error}），已强制断开')
                action.devices_tab[thread_id] = None
                action.adb_enable[thread_id] = False
        reply = QMessageBox.question(
            self, '关闭设备页',
            f'确定关闭 设备{thread_id+1}（{self.tabWidget.tabText(thread_id)}）吗？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        #停止后台线程（此时空闲，正常退出）
        worker = self.workers[thread_id]
        if worker is not None:
            worker.isRunning = False
        thread = self.threads[thread_id]
        thread.quit()
        thread.wait(2000)
        #同步移除所有槽位
        del self.tab[thread_id]
        del self.workers[thread_id]
        del self.threads[thread_id]
        del self.t_start[thread_id]
        del self.isRunning[thread_id]
        action.remove_thread_slot(thread_id)
        self.tabWidget.removeTab(thread_id)
        tab.deleteLater()
        #重排剩余worker的编号并重接finished信号，日志/状态路由保持正确
        for i, wk in enumerate(self.workers):
            if wk is not None:
                wk.thread_id = i
                try:
                    wk.finished.disconnect()
                except Exception:
                    pass
                wk.finished.connect(partial(self.thread_finished, thread_id=i))
        #刷新剩余页标题（编号前移）
        self._refresh_tab_titles()

    def _refresh_tab_titles(self):
        for i in range(self.tabWidget.count()):
            device = action.devices_tab[i] if i < len(action.devices_tab) else None
            if device:
                self.tabWidget.setTabText(
                    i, f'设备{i+1}：{action.device_display_name(action.adb_path, device)}'
                )
            else:
                self.tabWidget.setTabText(i, f'设备{i+1}：桌面版')

    def save_adb_port(self, port):
        save_adb_port(self.adb_config_path, port)
        if port not in self.saved_adb_ports:
            self.saved_adb_ports.append(port)

    def delete_saved_adb_port(self, port):
        delete_saved_adb_port(self.adb_config_path, port)
        if port in self.saved_adb_ports:
            self.saved_adb_ports.remove(port)

    #清空日志按键
    def click_clear(self,thread_id):
        self.tab[thread_id].textBrowser.clear()
    #重新加载图片模板
    def click_reset(self,thread_id):
        textBrowser=self.tab[thread_id].textBrowser
        if any(self.isRunning):
            textBrowser.append('请先停止所有脚本再重置图片')
            return
        try:
            images=action.load_imgs(self.template_worker.game_name)
        except Exception as e:
            textBrowser.append(f'图片加载失败：{e}')
            return
        if not images:
            textBrowser.append('图片加载失败：未找到图片')
            return
        self.template_worker.imgs=images
        for worker in self.workers:
            if worker is not None:
                worker.imgs=images
        textBrowser.append(f'已重新加载图片：{len(images)}张')
    #更新日志按键
    def update_text_browser(self,text,thread_id):
        self.tab[thread_id].textBrowser.append(text)
    #连接/断开按键
    def click_restart(self,thread_id):
        if self.isRunning[thread_id]:
            textBrowser=self.tab[thread_id].textBrowser
            textBrowser.append('脚本运行中，请先停止')
            return
        mutex.lock()  # Acquire the lock
        if action.devices_tab[thread_id]==None:
            action.startup(self)
        else:
            action.reset_resolution(self)
        mutex.unlock()  # Release the lock
    #六道：副本下拉变化时，联动刷新式神下拉(只显示该副本对应的式神)
    def update_liudao_shishen(self, tab, fuben):
        tab.comboBox_shishen.blockSignals(True)
        tab.comboBox_shishen.clear()
        for shishen in self.template_worker.LIUDAO_MAP.get(fuben, []):
            tab.comboBox_shishen.addItem(shishen)
        tab.comboBox_shishen.blockSignals(False)

    #选择脚本同时设置默认次数
    def click_list(self,thread_id):
        lineEdit=self.tab[thread_id].lineEdit
        lineEdit_loop=self.tab[thread_id].lineEdit_loop
        label_loop=self.tab[thread_id].label_loop
        listWidget=self.tab[thread_id].listWidget
        #current list index
        index=listWidget.currentRow()
        #Get function list from dummy worker (already created)
        if self.workers[thread_id] is None:
            dummy = game.Worker(thread_id)
            item = dummy.func[index]
        else:
            item = self.workers[thread_id].func[index]
        #设置默认次数
        lineEdit.setText(str(item['count_default']))
        #仅注册了loop_default的功能(目前只有15绘卷)显示循环输入框
        has_loop='loop_default' in item
        lineEdit_loop.setVisible(has_loop)
        label_loop.setVisible(has_loop)
        if has_loop:
            lineEdit_loop.setText(str(item['loop_default']))
        #仅need_liudao的功能(目前只有16六道)显示副本/式神下拉
        has_liudao=item.get('need_liudao', False)
        self.tab[thread_id].label_liudao.setVisible(has_liudao)
        self.tab[thread_id].comboBox_liudao.setVisible(has_liudao)
        self.tab[thread_id].label_shishen.setVisible(has_liudao)
        self.tab[thread_id].comboBox_shishen.setVisible(has_liudao)
    #自动显示最新日志
    def text_changed(self,thread_id):
        #current tab
        textBrowser=self.tab[thread_id].textBrowser
        #scroll to bottom
        scrollbar=textBrowser.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    def tab_changed(self, thread_id):
        pass
    #开始/停止按键
    def start_stop(self,thread_id):
        textBrowser=self.tab[thread_id].textBrowser
        listWidget=self.tab[thread_id].listWidget
        lineEdit=self.tab[thread_id].lineEdit
        lineEdit_loop=self.tab[thread_id].lineEdit_loop
        pushButton_start=self.tab[thread_id].pushButton_start
        pushButton_restart=self.tab[thread_id].pushButton_restart
        if self.threads[thread_id] and self.isRunning[thread_id]:
            #stop running job
            pushButton_start.setText('开始')
            pushButton_start.setEnabled(False)
            mutex.lock()  # Acquire the lock
            self.workers[thread_id].isRunning=False
            self.isRunning[thread_id]=False
            #if not self.threads[thread_id].wait(5000):  # Wait for 10 seconds
                #textBrowser.append('已强制停止！')
                #self.threads[thread_id].terminate()
            mutex.unlock()  # Release the lock
            #pushButton_start.setEnabled(True)
            #pushButton_restart.setEnabled(True)
        elif listWidget.selectedItems() and not self.isRunning[thread_id]:
            #已选择脚本，开始运行
            textBrowser.append(listWidget.currentItem().text())
            index=listWidget.currentRow()
            #设置次数(普通整数或inf)
            raw=lineEdit.text().strip().lower()
            if raw=='inf':
                mutex.lock()  # Acquire the lock
                cishu_max=float('inf')
                mutex.unlock()  # Release the lock
            else:
                try:
                    mutex.lock()  # Acquire the lock
                    cishu_max=int(raw)
                    mutex.unlock()  # Release the lock
                    if cishu_max<1 or cishu_max>9999:
                        raise Exception('数字超出范围（1-9999）')
                except ValueError:
                    textBrowser.append('请输入数字')
                    pushButton_start.setText('开始')
                    return
                except Exception as e:
                    textBrowser.append(f'数字超出范围（1-9999）: {e}')
                    pushButton_start.setText('开始')
                    return
            #循环次数(仅功能15绘卷的循环输入框，inf=不限循环)
            loop_max=None
            if lineEdit_loop.isVisible():
                lt=lineEdit_loop.text().strip().lower()
                if lt!='inf':
                    try:
                        mutex.lock()  # Acquire the lock
                        loop_max=int(lt)
                        mutex.unlock()  # Release the lock
                        if loop_max<1 or loop_max>9999:
                            raise Exception('数字超出范围（1-9999）')
                    except ValueError:
                        textBrowser.append('循环次数请输入数字或inf')
                        pushButton_start.setText('开始')
                        return
                    except Exception as e:
                        textBrowser.append(f'循环次数超出范围（1-9999）: {e}')
                        pushButton_start.setText('开始')
                        return

            if index==0:
                #debug has to be on main thread
                self.screen_show(thread_id)
            else:
                #✅ Lazy initialize worker if needed
                if self.workers[thread_id] is None:
                    self.workers[thread_id] = game.Worker(thread_id)
                    self.workers[thread_id].moveToThread(self.threads[thread_id])
                    # CRITICAL: Connect AFTER moveToThread() with QueuedConnection!
                    self.workers[thread_id].start_task.connect(self.workers[thread_id].execute_task, Qt.ConnectionType.QueuedConnection)
                    self.workers[thread_id].finished.connect(partial(self.thread_finished, thread_id=thread_id))
                    self.workers[thread_id].progress.connect(self.update_text_browser)
                
                # ✅ Emit signal to worker thread (queued, non-blocking)
                self.t_start[thread_id]=time.time()
                self.isRunning[thread_id]=True
                self.workers[thread_id].isRunning=True
                #功能15绘卷：循环轮数上限(None=不限)
                self.workers[thread_id].hj_loop_max=loop_max
                #功能16六道：把下拉选择的副本/式神传给worker
                if self.template_worker.func[index].get('need_liudao', False):
                    tab=self.tab[thread_id]
                    self.workers[thread_id].liudao_fuben=tab.comboBox_liudao.currentText()
                    self.workers[thread_id].liudao_shishen=tab.comboBox_shishen.currentText()
                pushButton_start.setText('停止')
                pushButton_restart.setEnabled(False)
                self.workers[thread_id].start_task.emit(index, cishu_max)
        elif not listWidget.selectedItems():
            #没有选择任何脚本
            textBrowser.append('无效选项')
    def worker_finished(self,thread_id):
        self.tab[thread_id].textBrowser.append('Worker finished')
        #self.workers[thread_id].quit()  # Wait for thread to fully exit
        return
    def thread_finished(self,thread_id):
        textBrowser=self.tab[thread_id].textBrowser
        pushButton_start=self.tab[thread_id].pushButton_start
        pushButton_restart=self.tab[thread_id].pushButton_restart
        # Thread stays alive - just update UI (don't quit or delete)
        self.workers[thread_id].isRunning=False
        self.isRunning[thread_id]=False

        #计时
        t_end = time.time()
        if self.t_start[thread_id]:
            hours, rem = divmod(t_end-self.t_start[thread_id], 3600)
            minutes, seconds = divmod(rem, 60)
            textBrowser.append('运行时间：{:0>2}:{:0>2}:{:0>2}'.format(int(hours),int(minutes),int(seconds)))
        textBrowser.append(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        #更新日志/按键
        pushButton_start.setText('开始')
        pushButton_restart.setEnabled(True)
        textBrowser.append('脚本已结束！')
        if action.devices_tab[thread_id] is None:
            self.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
            pushButton_restart.setText('连接ADB')
        action.alarm(1)
        
        pushButton_start.setEnabled(True)
        pushButton_restart.setEnabled(True)
    
    #屏幕截图和保存
    def screen_show(self,thread_id):
        from PyQt6.QtGui import QPixmap, QImage
        textBrowser=self.tab[thread_id].textBrowser
        #截屏
        try:
            screen=action.screenshot(thread_id)
        except action.AdbDeviceDisconnected as error:
            textBrowser.append(str(error))
            self.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
            self.tab[thread_id].pushButton_restart.setText('连接ADB')
            return
        if isinstance(screen, int) and screen == -1:
            textBrowser.append('截图失败')
            return
        textBrowser.append(f'截图分辨率: {screen.shape[1]}x{screen.shape[0]}')
        screen = screen[0:screen.shape[0], 0:screen.shape[1]]
        h, w, ch = screen.shape
        bytesPerLine = ch * w
        image = QImage(screen.data, w, h, bytesPerLine, QImage.Format.Format_RGB888)
        #save image
        if image.save('screenshot.png'):
            textBrowser.append('已保存截图到 screenshot.png')
        else:
            textBrowser.append('保存截图失败')

        # Create a popup window to display the screenshot
        popup = QDialog()
        popup.setWindowTitle('屏幕截图')
        popup_label = QLabel()
        popup_label.setPixmap(QPixmap.fromImage(image))
        popup_layout = QVBoxLayout()
        popup_layout.addWidget(popup_label)
        popup.setLayout(popup_layout)
        popup.adjustSize()
        popup.exec()
        
####################################################
def load_saved_adb_ports(config_path):
    config = configparser.ConfigParser()
    config.read(config_path)
    ports = config.get('adb', 'ports', fallback='').split(',')
    legacy_port = config.get('adb', 'port', fallback='')
    if legacy_port:
        ports.append(legacy_port)
    return list(dict.fromkeys(port.strip() for port in ports if port.strip()))


def save_adb_port(config_path, port):
    config = configparser.ConfigParser()
    config.read(config_path)
    if not config.has_section('adb'):
        config.add_section('adb')
    ports = load_saved_adb_ports(config_path)
    if port not in ports:
        ports.append(port)
    config.set('adb', 'ports', ','.join(ports))
    config.remove_option('adb', 'port')
    os.makedirs(os.path.dirname(os.path.abspath(config_path)), exist_ok=True)
    with open(config_path, 'w', encoding='utf-8') as config_file:
        config.write(config_file)


def delete_saved_adb_port(config_path, port):
    config = configparser.ConfigParser()
    config.read(config_path)
    if not config.has_section('adb'):
        return
    ports = [saved_port for saved_port in load_saved_adb_ports(config_path) if saved_port != port]
    legacy_port = config.get('adb', 'port', fallback='')
    if ports:
        config.set('adb', 'ports', ','.join(ports))
    else:
        config.remove_option('adb', 'ports')
    if legacy_port == port:
        config.remove_option('adb', 'port')
    with open(config_path, 'w', encoding='utf-8') as config_file:
        config.write(config_file)


if __name__ == '__main__':
    #全局异常钩子：任何未捕获异常写入error.log，避免程序无声崩溃
    def _crash_log(exc_type, exc_value, exc_tb):
        tb = ''.join(__import__('traceback').format_exception(exc_type, exc_value, exc_tb))
        print(tb)
        try:
            log_path = resource_path('error.log') if getattr(sys, 'frozen', False) else os.path.join(os.path.abspath(os.path.dirname(__file__)), 'error.log')
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + tb + '\n')
        except Exception:
            pass
    sys.excepthook = _crash_log

    # 初始化设置
    # Try multiple locations for config.ini: current working dir, bundled resources, script dir
    candidates = [os.path.join(os.getcwd(), 'config.ini'), resource_path('config.ini'), os.path.join(os.path.abspath(os.path.dirname(__file__)), 'config.ini')]
    config_path = None
    for c in candidates:
        if os.path.exists(c):
            config_path = c
            break
    if not config_path:
        print('config.ini not found; using built-in defaults')
        config_path = candidates[-1]
        # Provide reasonable defaults so the exe can run without external config
        config = configparser.ConfigParser(inline_comment_prefixes=';')
        config['general'] = {
            'Nthread': '2',
            'debug': 'False',
            'game': 'yys'
        }
    else:
        print('Using config:', config_path)
        config = configparser.ConfigParser(inline_comment_prefixes=';')
        config.sections()
        config.read(config_path)
    #inputs from terminal
    parser = argparse.ArgumentParser(description='Input parameters')
    parser.add_argument('-game', '--game', help='游戏名称')
    parser.add_argument('-debug', '--debug', type=int, help='Debug模式')
    parser.add_argument('--gui-test', action='store_true', help='Show a simple GUI test message box and exit')
    args = parser.parse_args()
    #debug模式
    debug_enabled = config['general']['debug'].lower() in ['true', '1', 'yes']
    if args.debug is not None:
        debug_enabled = str(args.debug) in ['1']
    if debug_enabled:
        import faulthandler
        faulthandler.enable()
    #游戏名
    game_name=config['general']['game']
    if args.game:
        game_name=args.game
    print(f'加载游戏脚本文件: {game_name}')
    # Add directory into module search list. When bundled, put the extracted resources path.
    game_path_candidate = resource_path(game_name)
    if os.path.isdir(game_path_candidate):
        sys.path.insert(0, game_path_candidate)
    else:
        # Fall back to original behavior (development environment)
        sys.path.insert(0, os.path.join(os.path.abspath(os.path.dirname(__file__)), game_name))

    # Import the game module and log detailed errors if it fails
    try:
        game = importlib.import_module(game_name)
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        log_path = resource_path('error.log') if getattr(sys, 'frozen', False) else os.path.join(os.path.abspath(os.path.dirname(__file__)), 'error.log')
        try:
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write('Failed to import game module:\n')
                f.write(tb)
        except Exception:
            pass
        print('Error importing game module:', e)
        print('Traceback written to', log_path)
        sys.exit(1)
    #总设备数量
    nthread=int(config['general']['Nthread'])
    print('线程总数量：',nthread)
    #初始化所有线程
    #action.init_thread_variable(nthread)
    #GUI
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path('icon.png')))
    # Quick GUI test if requested (helps verify bundled Qt works)
    if args.gui_test:
        QMessageBox.information(None, 'GUI Test', 'GUI is working (test).')
        sys.exit(0)
    window = MainWindow(
        nthread,
        saved_adb_ports=load_saved_adb_ports(config_path),
        adb_config_path=config_path,
    )
    window.show()
    #检测系统
    print(f'操作系统: {sys.platform}')
    
    #pyautogui.PAUSE = 0.05
    #pyautogui.FAILSAFE=False

    sys.exit(app.exec())
