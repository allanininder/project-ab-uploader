"""Fixed browser automation; no model, no AI service, no credential extraction."""
import re
import time
from pathlib import Path
from urllib.parse import urlparse


class NeedsUser(RuntimeError):
    pass


class ProfileNavigationError(NeedsUser):
    """Profile failed to load before any uploader action."""
    pass


class Browser:
    def __init__(self, profile, screenshots, stop, progress=lambda text: None):
        self.profile = Path(profile)
        self.screenshots = Path(screenshots)
        self.stop = stop
        self.progress = progress
        self.pw = None
        self.context = None
        self.page = None

    def open(self):
        if self.page is not None:
            try:
                if not self.page.is_closed():
                    # A cached Page can still look open after its driver died.
                    # Probe transport with a read before reusing the connection.
                    self.read_stable(self.page.title)
                    return
            except Exception as exc:
                if not self.driver_disconnected(exc):
                    raise
        if self.pw is not None:
            try:
                self.close()
            except Exception as exc:
                if not self.driver_disconnected(exc):
                    raise
        self._launch()

    def _launch(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        self.context = self.pw.chromium.launch_persistent_context(str(self.profile), channel='msedge',
                                                               headless=False, no_viewport=True,
                                                               locale='zh-TW')
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.page.set_default_timeout(15000)
        self.load_home()

    def load_home(self):
        from playwright.sync_api import TimeoutError

        for attempt in range(2):
            if self.stop.is_set():
                raise NeedsUser('已暫停，尚未上傳或分享')
            # The document may load slowly after the server has responded.
            # Profile and login checks still run before any composer action.
            if urlparse(self.page.url).hostname == 'www.instagram.com':
                return
            try:
                self.page.goto('https://www.instagram.com/', wait_until='commit', timeout=30000)
                return
            except TimeoutError as exc:
                if urlparse(self.page.url).hostname == 'www.instagram.com':
                    return
                if attempt == 1:
                    raise ProfileNavigationError('Instagram 首頁連線逾時，已嘗試 2 次，尚未上傳或分享') from exc
                self.progress('Instagram 首頁連線逾時，重新連線一次，尚未上傳或分享')

    def close(self):
        context, pw = self.context, self.pw
        self.pw = self.context = self.page = None
        error = None
        try:
            if context:
                context.close()
        except Exception as exc:
            error = exc
        finally:
            try:
                if pw:
                    pw.stop()
            except Exception as exc:
                if error is None:
                    error = exc
        if error is not None:
            raise error

    @staticmethod
    def driver_disconnected(exc):
        return 'connection closed while reading from the driver' in str(exc).lower()

    def check(self):
        # React/Instagram may replace the document between a URL check and
        # a read. Wait only for these read operations; never replay a click.
        return self.read_stable(self._check_once)

    @staticmethod
    def navigation_error(exc):
        return 'execution context was destroyed' in str(exc).lower()

    def read_stable(self, read, seconds=10):
        end = time.monotonic() + seconds
        while True:
            if self.stop.is_set():
                raise NeedsUser('已暫停；若曾按分享，先確認 IG 是否已發布')
            try:
                return read()
            except Exception as exc:
                if not self.navigation_error(exc) or time.monotonic() >= end:
                    raise
                self.page.wait_for_timeout(400)

    def _check_once(self):
        if self.stop.is_set():
            raise NeedsUser('已暫停；若曾按分享，先確認 IG 是否已發布')
        if not self.page or self.page.is_closed():
            raise NeedsUser('專用 Edge 已關閉，請重新開啟')
        u = urlparse(self.page.url)
        if u.hostname != 'www.instagram.com':
            raise NeedsUser('瀏覽器已離開 Instagram，請回到 IG')
        if re.search(r'/(challenge|accounts/login|accounts/update_risky_contactpoint|accounts/onetap)', u.path):
            raise NeedsUser('IG 需要登入或安全驗證，請在專用 Edge 親自完成')
        # Headings only: do not interpret words in a user's caption as challenges.
        headings = self.page.get_by_role('heading').all_text_contents()
        if any(re.search(r'電子郵件地址可能不安全|確認你的身分|確認您的身分|Try again later|Confirm your identity|Suspicious', h, re.I) for h in headings):
            raise NeedsUser('IG 出現驗證或限制提示，已暫停')

    def wait(self, condition, seconds, message):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.check()
            try:
                if condition():
                    return
            except Exception as exc:
                if not self.navigation_error(exc):
                    raise
            self.page.wait_for_timeout(400)
        raise NeedsUser(message)

    def button(self, names):
        pattern = re.compile('^(?:' + '|'.join(re.escape(n) for n in names) + ')$')
        return self.page.get_by_role('button', name=pattern).filter(visible=True)

    def unique_click(self, locator, label):
        self.check()
        self.wait(lambda: locator.count() == 1 and locator.is_visible(), 15, '找不到唯一按鈕：' + label)
        locator.click()

    def navigate_profile(self, account):
        from playwright.sync_api import TimeoutError

        url = 'https://www.instagram.com/' + account + '/'
        for attempt in range(3):
            self.check()
            # Every retry is still before Create/upload. Never discard a
            # composer or reload after a Share attempt.
            composer = self.page.get_by_role('heading', name=re.compile(
                r'^(建立新貼文|裁切|編輯|新 Reel|Crop|Edit|New reel|Create new post|分享中|Sharing)$', re.I))
            if self.read_stable(composer.count):
                raise NeedsUser('IG 仍有編輯中的貼文，請先處理並回到個人首頁')
            try:
                self.page.goto(url, wait_until='domcontentloaded', timeout=30000)
                self.check()
                return
            except Exception as exc:
                if isinstance(exc, TimeoutError):
                    reason = '載入逾時'
                elif 'net::err_aborted' in str(exc).lower():
                    reason = '載入中斷（ERR_ABORTED）'
                else:
                    raise
                if attempt == 2:
                    raise ProfileNavigationError(f'個人首頁{reason}，已嘗試 3 次，尚未上傳或分享') from exc
                self.progress(f'個人首頁{reason}，等待後重試（{attempt + 2}/3），尚未上傳或分享')
                if self.stop.wait(1):
                    raise NeedsUser('已暫停，尚未上傳或分享')

    def verify(self, account):
        self.open()
        self.check()
        # Preserve an existing composer; never navigate away and silently discard it.
        if self.read_stable(lambda: self.page.get_by_role('heading', name=re.compile(r'^(建立新貼文|裁切|編輯|新 Reel|Crop|Edit|New reel|Create new post|分享中|Sharing)$', re.I)).count()):
            raise NeedsUser('IG 仍有編輯中的貼文，請先處理並回到個人首頁')
        self.navigate_profile(account)
        self.wait(lambda: self.page.get_by_role('link', name=re.compile(r'^(編輯個人檔案|Edit profile)$')).count() == 1,
                  30, '無法確認這是自己帳號的個人首頁；請檢查登入帳號')
        profile_link = self.page.locator('a[href="/' + account + '/"]').filter(visible=True)
        if not self.read_stable(profile_link.count):
            raise NeedsUser('目前不是指定帳號 @' + account)
        return True

    def error_proof(self, job, exc):
        path = self.screenshots / f"error-{job['id']}-{int(time.time())}.jpg"
        try:
            self.screenshots.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(path), type='jpeg', timeout=5000)
            return f'{exc}；錯誤畫面：{path}'
        except Exception:
            return str(exc)

    def hover_sidebar_post(self, expanded_post):
        # Inspect the rendered icon rail. Only pointer movement is performed
        # until the Post entry can be identified in the expanded UI.
        icons = self.page.locator('svg:visible, [role="img"]:visible, nav img:visible')
        width = self.page.evaluate('window.innerWidth')
        targets = []
        for icon in icons.all():
            box = icon.bounding_box()
            if not box:
                continue
            x = box['x'] + box['width'] / 2
            if 0 <= x <= min(96, width * .15) and 8 <= box['width'] <= 64:
                label = icon.evaluate("""e => [e.getAttribute('aria-label'), e.querySelector('title')?.textContent,
                    e.closest('[aria-label]')?.getAttribute('aria-label'), e.closest('[title]')?.title].filter(Boolean).join(' ')""")
                priority = 0 if re.search(r'貼文|帖文|建立|Post|Create', label, re.I) else 1
                targets.append((priority, icon))
        for _, icon in sorted(targets, key=lambda item: item[0]):
            self.check()
            if not icon.is_visible():
                continue
            icon.hover(timeout=2500)
            deadline = time.monotonic() + .8
            while time.monotonic() < deadline:
                post = expanded_post()
                if post is not None:
                    post.hover()
                    post.click()
                    return True
                # For icon-only rails, a tooltip may be the only text.
                # Click the hovered icon only when its own row identifies Post.
                identified = icon.evaluate("""e => {
                    const row = e.closest('button,a,[role="link"],[role="button"],[role="menuitem"]') || e;
                    if (!row.matches(':hover')) return false;
                    const names = [row.innerText,row.title,row.getAttribute('aria-label'),
                        e.getAttribute('aria-label'),e.querySelector('title')?.textContent];
                    for (const id of (row.getAttribute('aria-describedby') || '').split(/\s+/))
                        if (id) names.push(document.getElementById(id)?.innerText);
                    return names.some(t => /^(貼文|帖文|Post|New post)$/i.test((t || '').trim()));
                }""")
                if identified:
                    icon.click()
                    return True
                self.page.wait_for_timeout(100)
        return False

    def open_composer(self):
        choose = self.button(['從電腦選擇', '從電腦選取', 'Select from computer'])
        labels = r'(?:建立(?:新貼文|貼文)?|新增貼文|新貼文|建立新帖子|创建|创建新帖子|Create(?: new post)?|New post)'
        pattern = re.compile(r'^' + labels + r'(?:\s*' + labels + r')*$', re.I)
        actions = self.page.get_by_role('button', name=pattern).or_(
            self.page.get_by_role('link', name=pattern)).filter(visible=True)
        menu_name = re.compile(r'^(?:貼文|帖文|Post)(?:\s*(?:貼文|帖文|Post))?$', re.I)
        menu = self.page.get_by_role('menuitem', name=menu_name).or_(
            self.page.get_by_role('button', name=menu_name)).or_(
            self.page.locator('[role="link"]:not([href]), a[href="#"]').and_(
                self.page.get_by_role('link', name=menu_name))).filter(visible=True)
        sidebar_title = self.page.get_by_text(re.compile(r'^(建立新內容|创建新内容|Create new content)$', re.I), exact=True).filter(visible=True)
        sidebar_text = self.page.get_by_text(re.compile(r'^(貼文|帖文|Post)$', re.I), exact=True).filter(visible=True)
        def expanded_post():
            if sidebar_title.count() != 1:
                return None
            anchor = sidebar_title.bounding_box()
            if not anchor:
                return None
            candidates = []
            for label in sidebar_text.all():
                box = label.bounding_box()
                if (box and anchor['y'] + anchor['height'] <= box['y'] <= anchor['y'] + 160
                        and abs(box['x'] - anchor['x']) <= 110):
                    candidates.append(label)
            return candidates[0] if len(candidates) == 1 else None
        self.check()
        if choose.count() == 1:
            return choose
        # Give the sidebar time to hydrate. Click only an unambiguous control.
        deadline = time.monotonic() + 8
        clicked = False
        scanned_icons = False
        while time.monotonic() < deadline:
            self.check()
            if choose.count() == 1:
                return choose
            direct = expanded_post()
            if direct is not None:
                direct.hover()
                direct.click()
                break
            if not scanned_icons and self.page.locator('svg:visible, [role="img"]:visible, nav img:visible').count():
                scanned_icons = True
                if self.hover_sidebar_post(expanded_post):
                    clicked = True
                    break
            if actions.count() == 1:
                actions.hover()
                self.page.wait_for_timeout(400)
                if choose.count() == 1:
                    return choose
                direct = expanded_post()
                if direct is not None:
                    direct.click()
                    break
                if menu.count() == 1:
                    menu.click()
                    break
                actions.click()
                clicked = True
                break
            self.page.wait_for_timeout(300)
        if clicked:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                self.check()
                if choose.count() == 1:
                    return choose
                if menu.count() == 1:
                    menu.click()
                    break
                self.page.wait_for_timeout(300)
        if choose.count() != 1:
            try:
                choose.wait_for(state='visible', timeout=2500)
            except Exception:
                self.check()
        if choose.count() != 1:
            self.progress('請點左欄「建立新內容」下方的「貼文」，停在「從電腦選擇」。程式會自動接手。')
            self.wait(lambda: choose.count() == 1, 180, '未看到選片視窗，已暫停。')
        return choose

    def prepare(self, job):
        self.verify(job['account'])
        path = Path(job['media_path'])
        if not path.is_file():
            raise NeedsUser('找不到影片：' + str(path))
        self.progress('選取影片：' + path.name)
        choose = self.open_composer()
        with self.page.expect_file_chooser(timeout=15000) as chooser:
            choose.click()
        chooser.value.set_files(str(path))
        crop = self.button(['選擇「裁切」', 'Select crop'])
        modal_ok = self.button(['確定', 'OK'])
        end = time.monotonic() + 120
        while time.monotonic() < end:
            self.check()
            if self.read_stable(lambda: self.page.get_by_role('heading', name=re.compile(r'影片貼文現在會以 Reel|Video posts are now shared as reels', re.I)).count()):
                self.unique_click(modal_ok, '確定')
            if self.read_stable(crop.count):
                break
            self.page.wait_for_timeout(500)
        else:
            raise NeedsUser('影片未完成載入，請保留畫面供檢查')
        # Known IG markup contains nested duplicate crop buttons: inner one is last.
        self.check()
        crop.last.click()
        original = self.page.get_by_role('button', name=re.compile(r'^(原始|Original)(?:\s|$)')).filter(visible=True)
        self.unique_click(original, '原始比例')
        self.unique_click(self.button(['下一步', 'Next']), '下一步')
        self.wait(lambda: self.page.get_by_role('heading', name=re.compile(r'^(編輯|Edit)$')).is_visible(), 20, '未到達編輯頁')
        self.unique_click(self.button(['下一步', 'Next']), '下一步')
        self.wait(lambda: self.page.get_by_role('heading', name=re.compile(r'^(新 Reel|New reel|Create new post)$', re.I)).is_visible(), 20, '未到達文案頁')
        field = self.page.get_by_role('textbox', name=re.compile(r'^(新增說明文字……|Write a caption\.\.\.)$'))
        self.wait(lambda: field.count() == 1, 15, '找不到文案欄位')
        field.fill(job['caption'])
        self.assert_ready(job)
        self.progress('已準備影片與文案，尚未按分享')

    def assert_ready(self, job):
        # Only replay validation reads. Filling/uploading/clicking stays outside.
        return self.read_stable(lambda: self._assert_ready_once(job))

    def _assert_ready_once(self, job):
        self.check()
        field = self.page.get_by_role('textbox', name=re.compile(r'^(新增說明文字……|Write a caption\.\.\.)$'))
        if field.count() != 1:
            raise NeedsUser('文案欄位不唯一，未執行分享')
        # Chromium innerText inserts an extra blank line around <div><br></div>.
        # Serialize the editable DOM lines instead of weakening the caption check.
        actual = field.evaluate('''e => {
            if ('value' in e) return e.value;
            let out = '';
            function walk(n) {
                if (n.nodeType === Node.TEXT_NODE) { out += n.nodeValue; return; }
                if (n.nodeType !== Node.ELEMENT_NODE) return;
                if (n.tagName === 'BR') { out += '\\n'; return; }
                if (['DIV','P'].includes(n.tagName) && out && !out.endsWith('\\n')) out += '\\n';
                for (const child of n.childNodes) walk(child);
            }
            for (const child of e.childNodes) walk(child);
            return out;
        }''')
        if actual.replace('\r\n', '\n').rstrip('\n') != job['caption'].rstrip('\n'):
            raise NeedsUser('文案核對不一致，未執行分享')
        if self.page.get_by_text(job['account'], exact=True).filter(visible=True).count() < 1:
            raise NeedsUser('文案頁無法確認發布帳號')
        # The Facebook share panel is present in the calibrated UI. A checked switch
        # within it must not silently cross-post to a different destination.
        panel = self.page.get_by_role('button', name=re.compile(r'^(分享到|Share to)(?:\s|$)'))
        if panel.count():
            parent = panel.locator('..')
            switches = parent.get_by_role('switch')
            if switches.count() and any(s.is_checked() for s in switches.all()):
                raise NeedsUser('分享到 Facebook 已開啟，請先手動關閉')
        if self.button(['分享', 'Share']).count() != 1:
            raise NeedsUser('分享按鈕不唯一')

    def submit(self, job, before_submit):
        self.assert_ready(job)
        before_submit()  # Persist uncertain state BEFORE the irreversible click.
        self.unique_click(self.button(['分享', 'Share']), '分享')
        success = self.page.get_by_role('heading', name=re.compile(r'^(我們已分享你的 Reel。|已分享 Reel|Your reel has been shared\.?|Reel shared)$', re.I))
        failed = self.page.get_by_role('heading', name=re.compile(r'無法分享|couldn.t be shared|Something went wrong', re.I))
        end = time.monotonic() + 300
        while time.monotonic() < end:
            self.check()
            try:
                has_failed = failed.filter(visible=True).count()
                has_succeeded = success.filter(visible=True).count()
            except Exception as exc:
                if not self.navigation_error(exc):
                    raise
                # Keep the original deadline and recheck login/security next
                # iteration. Never return to the Share click after submission.
                self.page.wait_for_timeout(600)
                continue
            if has_failed:
                raise NeedsUser('IG 顯示無法分享；不會自動重試')
            if has_succeeded:
                evidence = self.screenshots / f"published-{job['id']}-{int(time.time())}.jpg"
                # Completion is acknowledged even if writing a screenshot fails.
                try:
                    self.screenshots.mkdir(parents=True, exist_ok=True)
                    self.page.screenshot(path=str(evidence), type='jpeg')
                    proof = str(evidence)
                except Exception:
                    proof = 'IG 明確顯示已分享 Reel，截圖儲存失敗'
                return proof
            self.page.wait_for_timeout(600)
        raise NeedsUser('已按分享但未讀到成功結果；請在 IG 確認，程式不會自動重發')

    def finish_screen(self):
        done = self.button(['完成', 'Done'])
        self.check()
        if self.read_stable(done.count) != 1:
            raise NeedsUser('這篇已發布，但找不到唯一的完成按鈕')
        done.click()

