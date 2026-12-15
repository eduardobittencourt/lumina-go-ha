package dev.bittencourt.luminagoadb;

import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;

public class BootReceiver extends BroadcastReceiver {
    private static final int JOB_ID = 1;

    @Override
    public void onReceive(Context context, Intent intent) {
        AdbSettings.enable(context, String.valueOf(intent.getAction()));
        JobScheduler scheduler = context.getSystemService(JobScheduler.class);
        if (scheduler != null) {
            scheduler.schedule(
                    new JobInfo.Builder(
                                    JOB_ID, new ComponentName(context, EnableAdbJob.class))
                            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                            .setOverrideDeadline(120_000)
                            .build());
        }
    }
}
