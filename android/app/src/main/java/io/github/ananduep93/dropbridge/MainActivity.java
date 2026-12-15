package io.github.ananduep93.dropbridge;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.Camera;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.OpenableColumns;
import android.text.InputType;
import android.view.Gravity;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final long MAX = 256L * 1024 * 1024;
    private static final int BG=0xff0e1316, PANEL=0xff172125, INK=0xffecf5f4, MUTE=0xffabc1c2, MINT=0xff83f4d5, ERR=0xffffaaa7;
    private LinearLayout column;
    private TextView target, selected, status;
    private Button scan, paste, choose, send, cancel;
    private ProgressBar progress;
    private Pair pair;
    private Uri file;
    private String fileName="";
    private long size=-1;
    private boolean busy;
    private AlertDialog scanDialog;
    private Camera camera;
    private final AtomicBoolean decoding = new AtomicBoolean();
    private final ExecutorService scanPool = Executors.newSingleThreadExecutor();
    private final ExecutorService transferPool = Executors.newSingleThreadExecutor();
    private volatile HttpURLConnection connection;
    private volatile boolean cancelled;
    private Future<?> job;
    private volatile long lastFrame;
    private TextView updateText;
    private Button updateButton;
    private Updater.Release release;
    private boolean updating, waitingForInstallPermission;
    private final ExecutorService updatePool = Executors.newSingleThreadExecutor();

    private int dp(float v) { return Math.round(getResources().getDisplayMetrics().density*v); }
    private GradientDrawable bg(int color, int radius) { GradientDrawable d=new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); return d; }
    private TextView text(String name, int sp, int color) {
        TextView v=new TextView(this); v.setText(name); v.setTextSize(sp); v.setTextColor(color); return v;
    }
    private void add(LinearLayout to, View v, int gap) {
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2); p.topMargin=dp(gap); to.addView(v,p);
    }
    private Button button(LinearLayout box, String label, boolean primary, View.OnClickListener click) {
        Button b=new Button(this); b.setText(label); b.setAllCaps(false);
        b.setBackground(bg(primary?MINT:0xff2d4246, 10)); b.setTextColor(primary?BG:INK);
        b.setMinHeight(dp(49)); b.setOnClickListener(click); add(box,b,9); return b;
    }
    private LinearLayout panel() {
        LinearLayout box=new LinearLayout(this); box.setOrientation(1); box.setBackground(bg(PANEL,18));
        box.setPadding(dp(16),dp(14),dp(16),dp(16)); add(column,box,13); return box;
    }
    private TextView heading(String label, int size) {
        TextView v=text(label,size,INK); v.setTypeface(Typeface.DEFAULT,Typeface.BOLD); return v;
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView scroll=new ScrollView(this); scroll.setFillViewport(true); scroll.setBackgroundColor(BG);
        column=new LinearLayout(this); column.setOrientation(1);
        column.setPadding(dp(20),dp(24),dp(20),dp(24)); scroll.addView(column); setContentView(scroll);
        add(column,text("DROPBRIDGE  •  LOCAL WI-FI",13,MINT),0);
        add(column,heading("Send to laptop.",38),16);
        add(column,text("Connect both devices to the same trusted Wi-Fi.",16,MUTE),7);
        LinearLayout pairBox=panel();
        add(pairBox,heading("01. Pair your laptop",19),0);
        target=text("Not paired",15,MUTE); add(pairBox,target,4);
        scan=button(pairBox,"Scan laptop QR",true,v->askCamera());
        paste=button(pairBox,"Paste pairing link",false,v->pasteLink());
        LinearLayout fileBox=panel();
        add(fileBox,heading("02. Choose and send",19),0);
        selected=text("No file selected · up to 256 MB",15,MUTE); add(fileBox,selected,4);
        choose=button(fileBox,"Choose one file",false,v->pick());
        send=button(fileBox,"Send file",true,v->upload());
        cancel=button(fileBox,"Cancel",false,v->cancelUpload());
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100); progress.setProgressTintList(ColorStateList.valueOf(MINT)); progress.setVisibility(View.GONE); add(fileBox,progress,9);
        status=text("",15,MUTE); status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE); add(fileBox,status,8);
        add(column,text("Files stay on your Wi-Fi. Transfers are not encrypted.",13,MUTE),18);
        LinearLayout updateBox=panel();
        add(updateBox,heading("Updates",19),0);
        updateText=text("Version "+Updater.installedName(this),15,MUTE); add(updateBox,updateText,4);
        updateButton=button(updateBox,"Check for updates",false,v->{if(release!=null)installUpdate();else checkUpdate(true);});
        update();
        checkUpdate(false);
    }

    /** Asks GitHub for a newer release. A quiet check on launch shows nothing unless one exists. */
    private void checkUpdate(boolean manual) {
        if(updating)return;
        updating=true; updateButton.setEnabled(false); updateButton.setAlpha(.45f);
        if(manual)updateText.setText("Checking GitHub for a newer version…");
        updatePool.execute(()->{
            Updater.Release found=null; String error=null;
            try{found=Updater.check(this);}catch(IOException e){error=e.getMessage();}
            Updater.Release r=found; String err=error;
            runOnUiThread(()->{
                if(isDestroyed())return;
                updating=false; updateButton.setEnabled(true); updateButton.setAlpha(1f);
                if(r!=null){
                    release=r; updateButton.setText("Download and install "+r.tag);
                    updateButton.setBackground(bg(MINT,10)); updateButton.setTextColor(BG);
                    updateText.setTextColor(INK);
                    updateText.setText("Version "+r.tag+" is ready. You have "+Updater.installedName(this)+"."+(r.notes.trim().isEmpty()?"":"\n\n"+r.notes.trim()));
                } else if(manual){
                    updateText.setTextColor(err==null?MUTE:ERR);
                    updateText.setText(err==null?"You have the newest version ("+Updater.installedName(this)+").":err);
                }
            });
        });
    }

    private void installUpdate() {
        if(updating||release==null)return;
        if(Build.VERSION.SDK_INT>=26 && !getPackageManager().canRequestPackageInstalls()){
            waitingForInstallPermission=true;
            updateText.setTextColor(INK);
            updateText.setText("Allow DropBridge to install updates, then come back here.");
            startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:"+getPackageName())));
            return;
        }
        Updater.Release r=release;
        updating=true; updateButton.setEnabled(false); updateButton.setAlpha(.45f);
        updateText.setTextColor(MUTE); updateText.setText("Downloading "+r.tag+"…");
        updatePool.execute(()->{
            try{
                File apk=Updater.download(this,r,(done,total)->{
                    if(total<=0)return;
                    int pct=(int)(done*100/total);
                    runOnUiThread(()->{if(!isDestroyed())updateText.setText("Downloading "+r.tag+"… "+pct+"%");});
                });
                runOnUiThread(()->{
                    if(isDestroyed())return;
                    updating=false; updateButton.setEnabled(true); updateButton.setAlpha(1f);
                    updateText.setTextColor(INK); updateText.setText("Tap Install on the next screen to update to "+r.tag+".");
                    openInstaller(apk);
                });
            }catch(IOException e){
                runOnUiThread(()->{
                    if(isDestroyed())return;
                    updating=false; updateButton.setEnabled(true); updateButton.setAlpha(1f);
                    updateText.setTextColor(ERR); updateText.setText(e.getMessage());
                });
            }
        });
    }

    @SuppressWarnings("deprecation")
    private void openInstaller(File apk) {
        Intent i=new Intent(Intent.ACTION_VIEW);
        if(Build.VERSION.SDK_INT>=24){
            i.setDataAndType(UpdateFileProvider.uri(this),"application/vnd.android.package-archive");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } else i.setDataAndType(Uri.fromFile(apk),"application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try{startActivity(i);}catch(android.content.ActivityNotFoundException e){
            updateText.setTextColor(ERR); updateText.setText("This phone has no app installer DropBridge can open.");
        }
    }

    @Override public void onResume(){
        super.onResume();
        if(waitingForInstallPermission){
            waitingForInstallPermission=false;
            if(Build.VERSION.SDK_INT<26||getPackageManager().canRequestPackageInstalls())installUpdate();
            else {updateText.setTextColor(MUTE); updateText.setText("Updates need permission to install. Tap the button to try again.");}
        }
    }

    private void update() {
        boolean ready=pair!=null && file!=null && !busy && size<=MAX;
        scan.setEnabled(!busy); paste.setEnabled(!busy); choose.setEnabled(!busy); send.setEnabled(ready);
        for (Button b : new Button[]{scan,paste,choose,send}) b.setAlpha(b.isEnabled()?1f:.45f);
        cancel.setVisibility(busy?View.VISIBLE:View.GONE); cancel.setEnabled(busy&&!cancelled);
    }
    private void show(String message, int color) { status.setTextColor(color); status.setText(message); }
    private void paired(Pair p) {
        pair=p; target.setText("Paired to " + p.origin.substring(7)); target.setTextColor(MINT); show("",MUTE); update();
    }
    private void pasteLink() {
        EditText field=new EditText(this); field.setSingleLine(true); field.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
        field.setHint("Paste the link from DropBridge on Windows");
        field.setContentDescription("Laptop pairing link");
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Pair with laptop").setView(field)
            .setPositiveButton("Pair",null).setNegativeButton("Cancel",null).create();
        dialog.setOnShowListener(v->dialog.getButton(-1).setOnClickListener(b->{
            try { paired(Pair.parse(field.getText().toString())); dialog.dismiss(); }
            catch (IllegalArgumentException e) { field.setError(e.getMessage()); }
        }));
        dialog.show();
    }
    private void askCamera() {
        if (checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED) startScanner();
        else requestPermissions(new String[]{Manifest.permission.CAMERA},2);
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code,names,grants);
        if (code==2 && grants.length>0 && grants[0]==PackageManager.PERMISSION_GRANTED) startScanner();
        else if (code==2) show("Camera access is off. You can still paste the pairing link.",MUTE);
    }
    @SuppressWarnings("deprecation")
    private void startScanner() {
        lastFrame=0;
        LinearLayout body=new LinearLayout(this); body.setOrientation(1);
        TextView message=text("Point at the QR on your Windows dashboard.",15,MUTE);
        message.setPadding(dp(15),dp(4),dp(15),dp(12)); body.addView(message);
        SurfaceView preview=new SurfaceView(this);
        body.addView(preview,new LinearLayout.LayoutParams(-1,dp(312)));
        final AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Scan DropBridge QR").setView(body)
            .setNegativeButton("Cancel",null).create();
        scanDialog=dialog;
        dialog.setOnDismissListener(v->{closeCamera(); if(scanDialog==dialog) scanDialog=null;});
        preview.getHolder().addCallback(new SurfaceHolder.Callback() {
            public void surfaceCreated(SurfaceHolder h) {
                try {
                    int index=-1; Camera.CameraInfo info = new Camera.CameraInfo();
                    for(int i=0;i<Camera.getNumberOfCameras();i++) {
                        Camera.getCameraInfo(i,info);
                        if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK){index=i;break;}
                    }
                    if(index<0) throw new IOException("No rear camera");
                    camera=Camera.open(index);
                    int rotation=getWindowManager().getDefaultDisplay().getRotation();
                    int angle=rotation==Surface.ROTATION_90?90:rotation==Surface.ROTATION_180?180:rotation==Surface.ROTATION_270?270:0;
                    camera.setDisplayOrientation((info.orientation-angle+360)%360);
                    Camera.Parameters params=camera.getParameters();
                    List<String> focus=params.getSupportedFocusModes();
                    if(focus!=null && focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
                    params.setPreviewFormat(android.graphics.ImageFormat.NV21);
                    camera.setParameters(params);
                    Camera.Size s=camera.getParameters().getPreviewSize();
                    camera.setPreviewDisplay(h);
                    camera.setPreviewCallback((frame,source)->decode(frame,s.width,s.height,dialog,message));
                    camera.startPreview();
                } catch (Exception error) {
                    closeCamera(); message.setText("Couldn’t open the camera. Close this and paste the pairing link instead.");
                }
            }
            public void surfaceChanged(SurfaceHolder h,int f,int w,int height) {}
            public void surfaceDestroyed(SurfaceHolder h) { closeCamera(); }
        });
        dialog.show();
    }
    private void decode(byte[] frame,int w,int h,AlertDialog dialog,TextView message) {
        long now=SystemClock.elapsedRealtime();
        if(frame==null || frame.length<w*h || now-lastFrame<270 || !decoding.compareAndSet(false,true)) return;
        lastFrame=now;
        byte[] luma=Arrays.copyOf(frame,w*h);
        try {
            scanPool.execute(()->{
                try {
                    PlanarYUVLuminanceSource source=new PlanarYUVLuminanceSource(luma,w,h,0,0,w,h,false);
                    Map<DecodeHintType,Object> hints=new EnumMap<>(DecodeHintType.class);
                    hints.put(DecodeHintType.POSSIBLE_FORMATS,Collections.singletonList(BarcodeFormat.QR_CODE));
                    hints.put(DecodeHintType.TRY_HARDER,Boolean.TRUE);
                    Pair p=Pair.parse(new MultiFormatReader().decode(new BinaryBitmap(new HybridBinarizer(source)),hints).getText());
                    runOnUiThread(()->{if(scanDialog==dialog && dialog.isShowing()){paired(p);dialog.dismiss();}});
                } catch (NotFoundException ignored) {
                } catch (IllegalArgumentException e) {
                    runOnUiThread(()->{if(scanDialog==dialog)message.setText("That isn’t a DropBridge pairing code.");});
                } finally { decoding.set(false); }
            });
        } catch(RejectedExecutionException ignored) { decoding.set(false); }
    }
    private void closeCamera(){ Camera old=camera; camera=null; if(old!=null){try{old.setPreviewCallback(null);old.stopPreview();}catch(RuntimeException ignored){} old.release();} }
    @Override public void onPause(){ if(scanDialog!=null)scanDialog.dismiss(); super.onPause(); }

    private void pick(){
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        try { startActivityForResult(intent,3); } catch(Exception e){show("No file picker is available.",ERR);}
    }
    @Override public void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);
        if(code!=3 || result!=RESULT_OK || data==null || data.getData()==null) return;
        file=data.getData(); fileName="file"; size=-1;
        try(Cursor c=getContentResolver().query(file,null,null,null,null)){
            if(c!=null&&c.moveToFirst()){
                int n=c.getColumnIndex(OpenableColumns.DISPLAY_NAME), s=c.getColumnIndex(OpenableColumns.SIZE);
                if(n>=0&&!c.isNull(n))fileName=c.getString(n);
                if(s>=0&&!c.isNull(s))size=c.getLong(s);
            }
        }catch(Exception ignored){}
        progress.setVisibility(View.GONE);
        selected.setText(fileName + (size>=0 ? " · " + android.text.format.Formatter.formatFileSize(this,size) : ""));
        show(size>MAX?"This file is above the 256 MB limit.":"",size>MAX?ERR:MUTE);
        update();
    }
    private InputStream open(Uri source) throws IOException {
        InputStream in=getContentResolver().openInputStream(source);
        if(in==null) throw new IOException("Couldn’t read the selected file.");
        return in;
    }
    private void paintProgress(long current,long total) {
        int pct=total>0?(int)Math.min(100,(100*current)/total):0;
        runOnUiThread(()->{if(!isDestroyed()){progress.setIndeterminate(false);progress.setProgress(pct);}});
    }
    private void cancelUpload(){
        if(!busy||cancelled)return;
        cancelled=true; update(); show("Cancelling…",MUTE);
        final HttpURLConnection c=connection; final Future<?> running=job;
        // Closing the connection can touch the network, so it runs off the UI thread.
        new Thread(()->{if(c!=null)c.disconnect(); if(running!=null)running.cancel(true);}).start();
    }
    private void upload(){
        if(busy||pair==null||file==null||size>MAX)return;
        final Pair p=pair; final Uri uri=file; final String name=fileName; final long known=size;
        cancelled=false; busy=true; update(); progress.setVisibility(View.VISIBLE); progress.setProgress(0); progress.setIndeterminate(known<0);
        show(known<0?"Preparing the file…":"Sending…",MUTE);
        job=transferPool.submit(()->{
            File cache=null;
            boolean ok=false;
            String result;
            try{
                long length=known;
                if(length<0){
                    cache=File.createTempFile("dropbridge-upload-",".part",getCacheDir());
                    try(InputStream in=open(uri); OutputStream out=new FileOutputStream(cache)){
                        byte[] buffer=new byte[65536]; length=0;
                        for(int n;(n=in.read(buffer))!=-1;){if(cancelled)throw new IOException("Cancelled.");length+=n;if(length>MAX)throw new IOException("This file is above the 256 MB limit.");out.write(buffer,0,n);}
                    }
                }
                HttpURLConnection c=(HttpURLConnection)p.upload.openConnection(Proxy.NO_PROXY); connection=c;
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(8000);c.setReadTimeout(25000);
                c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(length);
                c.setRequestProperty("Authorization","Bearer "+p.token);
                c.setRequestProperty("X-DropBridge-Client","android-v1");
                c.setRequestProperty("X-File-Name",URLEncoder.encode(name,"UTF-8").replace("+","%20"));
                c.setRequestProperty("Content-Type","application/octet-stream");
                runOnUiThread(()->{if(!isDestroyed())show("Sending…",MUTE);});
                try(InputStream in=cache!=null?new FileInputStream(cache):open(uri);OutputStream out=c.getOutputStream()){
                    byte[] buf=new byte[65536];long done=0,tick=0;
                    for(int n;(n=in.read(buf))!=-1;){
                        if(cancelled||Thread.currentThread().isInterrupted())throw new IOException("Cancelled.");
                        if(done+n>length)throw new IOException("The selected file changed. Pick it again.");
                        out.write(buf,0,n);done+=n;
                        long now=SystemClock.elapsedRealtime();
                        if(now-tick>110){tick=now;paintProgress(done,length);}
                    }
                    if(done!=length)throw new IOException("The selected file changed. Pick it again.");
                }
                int statusCode=c.getResponseCode();
                InputStream response=statusCode==201?c.getInputStream():c.getErrorStream();
                String msg=null, saved=name;
                if(response!=null)try(InputStream in=response;ByteArrayOutputStream out=new ByteArrayOutputStream()){
                    byte[] b=new byte[512]; for(int n;out.size()<4096&&(n=in.read(b))!=-1;)out.write(b,0,n);
                    JSONObject json=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
                    msg=json.optString("error",null);saved=json.optString("name",name);
                }catch(Exception ignored){}
                ok=statusCode==201;
                result=ok?"Saved on your laptop: "+saved+(saved.endsWith(".blocked")?" (renamed so it can’t run by accident)":""):msg!=null?msg:"The laptop rejected the transfer ("+statusCode+").";
            }catch(SocketTimeoutException|ConnectException|NoRouteToHostException e){
                result="Couldn’t reach the laptop. Check Wi-Fi and keep the Windows receiver open.";
            }catch(IOException e){
                String msg=e.getMessage();
                result=msg!=null&&(msg.startsWith("This file")||msg.startsWith("The selected file"))?msg:"Transfer interrupted. Check Wi-Fi and try again.";
            }catch(Exception e){result="Couldn’t send the selected file. Please try again.";}
            finally{if(connection!=null){connection.disconnect();connection=null;}if(cache!=null)cache.delete();}
            if(cancelled&&!ok)result="Transfer cancelled.";
            final boolean success=ok; final String message=result;
            runOnUiThread(()->{
                if(isDestroyed())return;
                busy=false; cancelled=false; job=null; progress.setIndeterminate(false);progress.setProgress(success?100:0);
                if(success){file=null;selected.setText("No file selected · up to 256 MB");}
                else progress.setVisibility(View.GONE);
                show(message,success?MINT:ERR); update();
            });
        });
    }
    @Override public void onDestroy(){if(connection!=null)connection.disconnect();transferPool.shutdownNow();scanPool.shutdownNow();updatePool.shutdownNow();closeCamera();super.onDestroy();}
}
