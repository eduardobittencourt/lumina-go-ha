package dev.bittencourt.luminagoadb;

import android.app.job.JobParameters;
import android.app.job.JobService;

public class EnableAdbJob extends JobService {
    @Override
    public boolean onStartJob(JobParameters params) {
        AdbSettings.enable(this, "network_up");
        return false;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }
}
