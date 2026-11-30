package com.tenketsu.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.*;
import android.content.pm.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.text.*;
import android.text.format.DateFormat;
import android.util.TypedValue;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;

import java.text.SimpleDateFormat;
import java.util.*;

/** Tenketsu Launcher: the Tenketsu OS home screen for Android phones. Built from plain Android views, no libraries. */
public class MainActivity extends Activity {
    static final int[] ACCENTS = {0xff3fd0e0, 0xffa78bfa, 0xfff5b84a, 0xff9be15d, 0xffff6b9a};
    static final String[] ACCENT_NAMES = {"Cyan", "Violet", "Amber", "Lime", "Rose"};
    static final String ONE_PKG = "com.tenketsu.jarvis";

    SharedPreferences prefs;
    int accent;
    final List<App> apps = new ArrayList<>();
    FrameLayout root;
    AuroraView aurora;
    LinearLayout home, dock, drawer;
    TextView clock, date, hello, battery;
    EditText search, drawerSearch;
    GridView grid, results;
    AppAdapter gridAdapter, resultAdapter;
    final Handler h = new Handler(Looper.getMainLooper());
    GestureDetector gd;
    float downY;

    boolean inside(View v, MotionEvent e) {
        int[] l = new int[2]; v.getLocationOnScreen(l);
        return e.getRawX() >= l[0] && e.getRawX() <= l[0] + v.getWidth() && e.getRawY() >= l[1] && e.getRawY() <= l[1] + v.getHeight();
    }

    @Override public boolean dispatchTouchEvent(MotionEvent ev) {
        if (ev.getActionMasked() != MotionEvent.ACTION_MOVE) android.util.Log.d("TKL", "touch " + ev.getActionMasked() + " y=" + ev.getRawY());
        if (gd != null && drawer.getVisibility() != View.VISIBLE) gd.onTouchEvent(ev);
        return super.dispatchTouchEvent(ev);
    }

    static class App {
        String label, pkg, cls; Drawable icon;
        ComponentName cn() { return new ComponentName(pkg, cls); }
        String key() { return pkg + "/" + cls; }
    }

    int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()); }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("tk", MODE_PRIVATE);
        accent = ACCENTS[prefs.getInt("accent", 0)];
        Window w = getWindow();
        w.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        build();
        loadApps();
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_PACKAGE_ADDED); f.addAction(Intent.ACTION_PACKAGE_REMOVED); f.addAction(Intent.ACTION_PACKAGE_CHANGED);
        f.addDataScheme("package");
        registerReceiver(pkgReceiver, f);
        registerReceiver(batReceiver, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
    }

    final BroadcastReceiver pkgReceiver = new BroadcastReceiver() { @Override public void onReceive(Context c, Intent i) { loadApps(); } };
    final BroadcastReceiver batReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            int lvl = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), sc = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int st = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            boolean ch = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
            if (battery != null && lvl >= 0) battery.setText((ch ? "⚡ " : "") + (lvl * 100 / sc) + "%");
        }
    };

    @Override protected void onDestroy() { super.onDestroy(); unregisterReceiver(pkgReceiver); unregisterReceiver(batReceiver); }
    @Override protected void onResume() { super.onResume(); tick.run(); aurora.setRunning(true); }
    @Override protected void onPause() { super.onPause(); h.removeCallbacks(tick); aurora.setRunning(false); }
    @Override public void onBackPressed() { if (drawer.getVisibility() == View.VISIBLE) closeDrawer(); else clearSearch(); }
    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); if (Intent.ACTION_MAIN.equals(i.getAction())) { closeDrawer(); clearSearch(); } }

    final Runnable tick = new Runnable() {
        @Override public void run() {
            Date d = new Date();
            clock.setText(DateFormat.format(DateFormat.is24HourFormat(MainActivity.this) ? "HH:mm" : "h:mm", d));
            date.setText(new SimpleDateFormat("EEEE, d MMMM", Locale.getDefault()).format(d));
            int hr = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
            String g = hr < 5 ? "Good night" : hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
            String n = prefs.getString("name", "");
            hello.setText(n.isEmpty() ? g : g + ", " + n);
            h.postDelayed(this, 10000);
        }
    };

    GradientDrawable glass(int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(0xA0121216); g.setCornerRadius(dp(radius)); g.setStroke(dp(1), 0x1Affffff);
        return g;
    }

    TextView text(float sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setTextSize(sp); t.setTextColor(color);
        t.setTypeface(Typeface.create("sans-serif" + (bold ? "-medium" : "-light"), Typeface.NORMAL));
        return t;
    }

    void build() {
        root = new FrameLayout(this);
        aurora = new AuroraView(this, accent);
        root.addView(aurora, new FrameLayout.LayoutParams(-1, -1));

        home = new LinearLayout(this);
        home.setOrientation(LinearLayout.VERTICAL);
        home.setPadding(dp(22), dp(54), dp(22), dp(18));
        root.addView(home, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView brand = text(13, 0xffb4b4bd, true);
        brand.setText("TENKETSU"); brand.setLetterSpacing(0.25f);
        battery = text(13, 0xffb4b4bd, true);
        topRow.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        topRow.addView(battery);
        home.addView(topRow);

        clock = text(78, 0xfff1f1f3, false);
        clock.setPadding(0, dp(26), 0, 0);
        home.addView(clock);
        date = text(17, 0xffb4b4bd, false);
        home.addView(date);
        hello = text(15, accent, true);
        hello.setPadding(0, dp(6), 0, dp(22));
        home.addView(hello);

        // search bar
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackground(glass(26));
        bar.setPadding(dp(18), 0, dp(8), 0);
        search = new EditText(this);
        search.setHint("Search apps & web, or ask Tenketsu One");
        search.setHintTextColor(0xff7d7d88); search.setTextColor(0xfff1f1f3); search.setTextSize(15);
        search.setBackground(null); search.setSingleLine(); search.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        bar.addView(search, new LinearLayout.LayoutParams(0, dp(52), 1));
        TextView one = text(13, 0xff041014, true);
        one.setText("✦ Ask"); one.setGravity(Gravity.CENTER); one.setPadding(dp(14), 0, dp(14), 0);
        GradientDrawable ab = new GradientDrawable(); ab.setColor(accent); ab.setCornerRadius(dp(20)); one.setBackground(ab);
        one.setOnClickListener(v -> askOne(search.getText().toString().trim()));
        bar.addView(one, new LinearLayout.LayoutParams(-2, dp(38)));
        home.addView(bar, new LinearLayout.LayoutParams(-1, dp(52)));

        results = new GridView(this);
        results.setNumColumns(4); results.setVerticalSpacing(dp(6)); results.setSelector(new ColorDrawable(0));
        resultAdapter = new AppAdapter(new ArrayList<>());
        results.setAdapter(resultAdapter);
        results.setVisibility(View.GONE);
        results.setOnItemClickListener((p, v, pos, id) -> launch(resultAdapter.items.get(pos)));
        results.setOnItemLongClickListener((p, v, pos, id) -> { appMenu(resultAdapter.items.get(pos)); return true; });
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, 0, 1); rlp.topMargin = dp(14);
        home.addView(results, rlp);
        View spacer = new View(this);
        spacer.setTag("spacer");
        home.addView(spacer, new LinearLayout.LayoutParams(-1, 0, 1));

        TextView hint = text(12, 0xff7d7d88, false);
        hint.setText("Swipe up for all apps · long-press for settings");
        hint.setGravity(Gravity.CENTER); hint.setPadding(0, 0, 0, dp(10));
        home.addView(hint);

        dock = new LinearLayout(this);
        dock.setGravity(Gravity.CENTER);
        dock.setBackground(glass(28));
        dock.setPadding(dp(8), dp(10), dp(8), dp(10));
        home.addView(dock, new LinearLayout.LayoutParams(-1, -2));

        search.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            public void onTextChanged(CharSequence s, int a, int b, int c) {}
            public void afterTextChanged(Editable s) { filterHome(s.toString()); }
        });
        search.setOnEditorActionListener((v, id, e) -> {
            String q = search.getText().toString().trim();
            if (q.isEmpty()) return true;
            if (!resultAdapter.items.isEmpty()) launch(resultAdapter.items.get(0)); else webSearch(q);
            return true;
        });

        // app drawer
        drawer = new LinearLayout(this);
        drawer.setOrientation(LinearLayout.VERTICAL);
        drawer.setBackgroundColor(0xE607070a);
        drawer.setPadding(dp(16), dp(50), dp(16), dp(16));
        drawer.setVisibility(View.GONE);
        drawerSearch = new EditText(this);
        drawerSearch.setHint("Search apps"); drawerSearch.setHintTextColor(0xff7d7d88); drawerSearch.setTextColor(0xfff1f1f3);
        drawerSearch.setBackground(glass(22)); drawerSearch.setPadding(dp(18), 0, dp(18), 0); drawerSearch.setSingleLine();
        drawer.addView(drawerSearch, new LinearLayout.LayoutParams(-1, dp(46)));
        grid = new GridView(this);
        grid.setNumColumns(4); grid.setVerticalSpacing(dp(10)); grid.setSelector(new ColorDrawable(0));
        gridAdapter = new AppAdapter(new ArrayList<>());
        grid.setAdapter(gridAdapter);
        grid.setOnItemClickListener((p, v, pos, id) -> launch(gridAdapter.items.get(pos)));
        grid.setOnItemLongClickListener((p, v, pos, id) -> { appMenu(gridAdapter.items.get(pos)); return true; });
        LinearLayout.LayoutParams glp = new LinearLayout.LayoutParams(-1, 0, 1); glp.topMargin = dp(14);
        drawer.addView(grid, glp);
        drawerSearch.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            public void onTextChanged(CharSequence s, int a, int b, int c) {}
            public void afterTextChanged(Editable s) { gridAdapter.set(filter(s.toString())); }
        });
        root.addView(drawer, new FrameLayout.LayoutParams(-1, -1));

        // gestures (handled for the whole screen in dispatchTouchEvent): swipe up = drawer, swipe down = notifications,
        // long-press on empty space = launcher settings
        gd = new GestureDetector(this, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { downY = e.getRawY(); return true; }
            @Override public boolean onFling(MotionEvent a, MotionEvent b, float vx, float vy) {
                float dy = b.getRawY() - downY;
                android.util.Log.d("TKL", "fling dy=" + dy + " vy=" + vy);
                if (dy < -dp(70) && Math.abs(vy) > Math.abs(vx)) { openDrawer(); return true; }
                if (dy > dp(70) && Math.abs(vy) > Math.abs(vx)) { expandNotifications(); return true; }
                return false;
            }
            @Override public void onLongPress(MotionEvent e) {
                if (inside(dock, e) || inside(search, e) || results.getVisibility() == View.VISIBLE) return;
                settings();
            }
        });
        setContentView(root);
    }

    void filterHome(String q) {
        boolean on = !q.trim().isEmpty();
        results.setVisibility(on ? View.VISIBLE : View.GONE);
        home.findViewWithTag("spacer").setVisibility(on ? View.GONE : View.VISIBLE);
        if (on) resultAdapter.set(filter(q));
    }

    List<App> filter(String q) {
        q = q.trim().toLowerCase(Locale.ROOT);
        if (q.isEmpty()) return new ArrayList<>(apps);
        List<App> starts = new ArrayList<>(), has = new ArrayList<>();
        for (App a : apps) {
            String l = a.label.toLowerCase(Locale.ROOT);
            if (l.startsWith(q)) starts.add(a); else if (l.contains(q) || a.pkg.contains(q)) has.add(a);
        }
        starts.addAll(has);
        return starts;
    }

    void clearSearch() { search.setText(""); hideKeyboard(); }
    void hideKeyboard() { ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(root.getWindowToken(), 0); }

    void openDrawer() {
        gridAdapter.set(filter(drawerSearch.getText().toString()));
        drawer.setAlpha(0); drawer.setTranslationY(dp(60)); drawer.setVisibility(View.VISIBLE);
        drawer.animate().alpha(1).translationY(0).setDuration(220).start();
    }
    void closeDrawer() { drawer.setVisibility(View.GONE); drawerSearch.setText(""); hideKeyboard(); }

    @SuppressWarnings({"WrongConstant", "JavaReflectionMemberAccess"})
    void expandNotifications() {
        try {
            Object sb = getSystemService("statusbar");
            Class.forName("android.app.StatusBarManager").getMethod("expandNotificationsPanel").invoke(sb);
        } catch (Exception ignored) {}
    }

    void loadApps() {
        PackageManager pm = getPackageManager();
        Intent i = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> ris = pm.queryIntentActivities(i, 0);
        apps.clear();
        for (ResolveInfo ri : ris) {
            if (ri.activityInfo.packageName.equals(getPackageName())) continue;
            App a = new App();
            a.label = String.valueOf(ri.loadLabel(pm)); a.pkg = ri.activityInfo.packageName; a.cls = ri.activityInfo.name;
            a.icon = ri.loadIcon(pm);
            apps.add(a);
        }
        Collections.sort(apps, (x, y) -> x.label.compareToIgnoreCase(y.label));
        renderDock();
        if (drawer.getVisibility() == View.VISIBLE) gridAdapter.set(filter(drawerSearch.getText().toString()));
    }

    List<String> pins() {
        String s = prefs.getString("dock", null);
        if (s != null) return new ArrayList<>(Arrays.asList(s.isEmpty() ? new String[0] : s.split("\\|")));
        // first run: phone, messages, Tenketsu One, camera, browser
        List<String> out = new ArrayList<>();
        String[][] wants = {{Intent.ACTION_DIAL, null}, {Intent.ACTION_MAIN, Intent.CATEGORY_APP_MESSAGING}, {"one", null},
                {"android.media.action.STILL_IMAGE_CAMERA", null}, {Intent.ACTION_MAIN, Intent.CATEGORY_APP_BROWSER}};
        PackageManager pm = getPackageManager();
        for (String[] wnt : wants) {
            String pkg = null;
            if ("one".equals(wnt[0])) pkg = ONE_PKG;
            else {
                Intent it = new Intent(wnt[0]); if (wnt[1] != null) it.addCategory(wnt[1]);
                ResolveInfo ri = pm.resolveActivity(it, PackageManager.MATCH_DEFAULT_ONLY);
                if (ri != null && ri.activityInfo != null && !"android".equals(ri.activityInfo.packageName)) pkg = ri.activityInfo.packageName;
            }
            if (pkg == null) continue;
            for (App a : apps) if (a.pkg.equals(pkg)) { out.add(a.key()); break; }
        }
        return out;
    }

    void savePins(List<String> p) { prefs.edit().putString("dock", TextUtils.join("|", p)).apply(); renderDock(); }

    void renderDock() {
        dock.removeAllViews();
        List<String> p = pins();
        int n = 0;
        for (String k : p) for (App a : apps) if (a.key().equals(k)) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(a.icon); iv.setPadding(dp(6), 0, dp(6), 0);
            iv.setContentDescription(a.label);
            iv.setOnClickListener(v -> launch(a));
            iv.setOnLongClickListener(v -> { appMenu(a); return true; });
            dock.addView(iv, new LinearLayout.LayoutParams(0, dp(54), 1));
            n++;
        }
        TextView all = text(22, 0xffe6e6ea, true);
        all.setText("⋮⋮"); all.setGravity(Gravity.CENTER); all.setContentDescription("All apps");
        all.setOnClickListener(v -> openDrawer());
        dock.addView(all, new LinearLayout.LayoutParams(0, dp(54), 1));
    }

    void launch(App a) {
        try {
            Intent i = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(a.cn())
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            startActivity(i);
            h.postDelayed(() -> { clearSearch(); closeDrawer(); }, 400);
        } catch (Exception e) { Toast.makeText(this, "Couldn't open " + a.label, Toast.LENGTH_SHORT).show(); }
    }

    void webSearch(String q) {
        String pc = prefs.getString("pc", "").trim();
        String url = pc.isEmpty() ? "https://duckduckgo.com/?q=" + Uri.encode(q)
                : "http://" + pc.replaceAll("^https?://", "").replaceAll("/$", "") + (pc.contains(":") ? "" : ":18790") + "/?q=" + Uri.encode(q);
        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); clearSearch(); }
        catch (Exception e) { Toast.makeText(this, "No browser found", Toast.LENGTH_SHORT).show(); }
    }

    void askOne(String q) {
        Intent i = getPackageManager().getLaunchIntentForPackage(ONE_PKG);
        if (i == null) {
            new AlertDialog.Builder(this).setTitle("Tenketsu One").setMessage("Tenketsu One isn't installed on this phone yet. Get the free app?")
                    .setPositiveButton("Get it", (d, w) -> startActivity(new Intent(Intent.ACTION_VIEW,
                            Uri.parse("https://github.com/dattebayostorm-jpg/tenketsu-one/releases/latest/download/TenketsuOne-Android-2.2.apk"))))
                    .setNegativeButton("Not now", null).show();
            return;
        }
        if (!q.isEmpty()) {
            i.putExtra(Intent.EXTRA_TEXT, q); i.putExtra("query", q);
            ((android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("ask", q));
        }
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(i);
        clearSearch();
    }

    void appMenu(App a) {
        List<String> p = pins();
        boolean pinned = p.contains(a.key());
        String[] items = {pinned ? "Remove from dock" : "Add to dock", "App info", "Uninstall"};
        new AlertDialog.Builder(this).setTitle(a.label).setItems(items, (d, w) -> {
            if (w == 0) { if (pinned) p.remove(a.key()); else if (p.size() < 6) p.add(a.key()); else Toast.makeText(this, "The dock is full (6 apps)", Toast.LENGTH_SHORT).show(); savePins(p); }
            if (w == 1) startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + a.pkg)));
            if (w == 2) startActivity(new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + a.pkg)));
        }).show();
    }

    void settings() {
        String[] items = {"Accent colour", "Your name", "PC address for Tenketsu Search", "Wallpaper motion: " + (prefs.getBoolean("still", false) ? "off" : "on"),
                "Reset dock", "Set as default home app", "About"};
        new AlertDialog.Builder(this).setTitle("Tenketsu Launcher").setItems(items, (d, w) -> {
            if (w == 0) new AlertDialog.Builder(this).setTitle("Accent colour").setItems(ACCENT_NAMES, (d2, k) -> { prefs.edit().putInt("accent", k).apply(); recreate(); }).show();
            if (w == 1) ask("Your name", "name", "Shown in the greeting");
            if (w == 2) ask("PC address", "pc", "Your PC's address on Wi-Fi, e.g. 192.168.1.5. Web searches then use Tenketsu Search on your PC (Tenketsu OS or Tenketsu One).");
            if (w == 3) { prefs.edit().putBoolean("still", !prefs.getBoolean("still", false)).apply(); recreate(); }
            if (w == 4) { prefs.edit().remove("dock").apply(); renderDock(); }
            if (w == 5) startActivity(new Intent(Settings.ACTION_HOME_SETTINGS));
            if (w == 6) new AlertDialog.Builder(this).setTitle("Tenketsu Launcher 1.0").setMessage("The Tenketsu OS home screen for phones, by Tenketsu Systems.\n\nSwipe up: all apps\nSwipe down: notifications\nLong-press: settings\nLong-press an app: dock, info, uninstall").setPositiveButton("OK", null).show();
        }).show();
    }

    void ask(String title, String key, String msg) {
        EditText e = new EditText(this);
        e.setText(prefs.getString(key, "")); e.setSingleLine();
        FrameLayout f = new FrameLayout(this); f.setPadding(dp(20), dp(8), dp(20), 0); f.addView(e);
        new AlertDialog.Builder(this).setTitle(title).setMessage(msg).setView(f)
                .setPositiveButton("Save", (d, w) -> { prefs.edit().putString(key, e.getText().toString().trim()).apply(); tick.run(); })
                .setNegativeButton("Cancel", null).show();
    }

    class AppAdapter extends BaseAdapter {
        List<App> items;
        AppAdapter(List<App> l) { items = l; }
        void set(List<App> l) { items = l; notifyDataSetChanged(); }
        public int getCount() { return items.size(); }
        public Object getItem(int i) { return items.get(i); }
        public long getItemId(int i) { return i; }
        public View getView(int i, View v, ViewGroup parent) {
            LinearLayout cell;
            if (v instanceof LinearLayout) cell = (LinearLayout) v;
            else {
                cell = new LinearLayout(MainActivity.this);
                cell.setOrientation(LinearLayout.VERTICAL); cell.setGravity(Gravity.CENTER_HORIZONTAL);
                cell.setPadding(0, dp(8), 0, dp(8));
                ImageView iv = new ImageView(MainActivity.this);
                cell.addView(iv, new LinearLayout.LayoutParams(dp(54), dp(54)));
                TextView t = text(12, 0xffe6e6ea, false);
                t.setGravity(Gravity.CENTER); t.setMaxLines(1); t.setEllipsize(TextUtils.TruncateAt.END); t.setPadding(dp(2), dp(6), dp(2), 0);
                t.setShadowLayer(4, 0, 1, 0xaa000000);
                cell.addView(t, new LinearLayout.LayoutParams(-1, -2));
            }
            App a = items.get(i);
            ((ImageView) cell.getChildAt(0)).setImageDrawable(a.icon);
            ((TextView) cell.getChildAt(1)).setText(a.label);
            return cell;
        }
    }

    /** Animated aurora wallpaper: three soft colour blobs drifting slowly (same look as the Tenketsu OS desktop). */
    class AuroraView extends View {
        final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        final int[] cols;
        long t0 = SystemClock.uptimeMillis();
        boolean running;
        AuroraView(Context c, int acc) { super(c); cols = new int[]{acc, 0xff7c5cff, 0xff1e90ff}; }
        void setRunning(boolean r) { running = r && !prefs.getBoolean("still", false); invalidate(); }
        @Override protected void onDraw(Canvas c) {
            int w = getWidth(), hh = getHeight();
            c.drawColor(0xff07070a);
            float t = (SystemClock.uptimeMillis() - t0) / 9000f;
            float[][] base = {{0.15f, 0.12f, 0.75f}, {0.95f, 0.45f, 0.65f}, {0.45f, 1.05f, 0.6f}};
            int[] alpha = {120, 95, 80};
            for (int k = 0; k < 3; k++) {
                float cx = w * (base[k][0] + 0.12f * (float) Math.sin(t + k * 2.1));
                float cy = hh * (base[k][1] + 0.08f * (float) Math.cos(t * 0.8 + k * 1.7));
                float r = Math.max(w, hh) * base[k][2];
                int col = (cols[k] & 0x00ffffff) | (alpha[k] << 24);
                p.setShader(new RadialGradient(cx, cy, r, new int[]{col, col & 0x00ffffff}, null, Shader.TileMode.CLAMP));
                c.drawCircle(cx, cy, r, p);
            }
            p.setShader(null);
            p.setColor(0x55000000);
            c.drawRect(0, 0, w, hh, p);
            if (running) postInvalidateDelayed(50);
        }
    }
}
